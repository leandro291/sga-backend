"""Primer ingreso: `GET /yo` crea la cuenta desde el claim `rol` (sin red)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import primer_ingreso
from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app
from app.modules.estructura_academica import service as estructura
from app.modules.identidad import service as identidad
from app.modules.identidad.models import (
    Docente,
    Persona,
    Rol,
    Usuario,
    UsuarioRol,
)
from app.modules.identidad.service import enlazar_usuario
from app.modules.matricula import service as matricula
from app.modules.matricula.exceptions import SinCodigoLibre
from app.modules.matricula.models import Estudiante, Matricula
from app.modules.pagos import service as pagos
from app.modules.pagos.models import ConceptoPago, Deuda
from app.modules.planes_estudio.models import PlanEstudios
from app.modules.programacion import service as programacion
from app.modules.programacion.models import Periodo, Seccion
from app.seed.clerk import personas_demo

pytestmark = pytest.mark.anyio

PROHIBIDO = {"detail": "No tienes permiso para entrar aquí."}


@pytest.fixture
async def bd(sesion_demo: AsyncSession) -> AsyncIterator[AsyncSession]:
    """La sesión del seed; al terminar borra lo que las pruebas crearon."""
    ultimo = await sesion_demo.scalar(select(func.max(Persona.id)))
    yield sesion_demo
    await sesion_demo.rollback()
    nuevas = Persona.id > ultimo
    await sesion_demo.execute(delete(Deuda).where(Deuda.persona_id > ultimo))
    for tabla in (UsuarioRol, Usuario):
        await sesion_demo.execute(delete(tabla))
    await sesion_demo.execute(delete(Estudiante).where(Estudiante.persona_id > ultimo))
    await sesion_demo.execute(delete(Docente).where(Docente.persona_id > ultimo))
    await sesion_demo.execute(delete(Persona).where(nuevas))
    await sesion_demo.commit()


def _claims(rol: Any = "estudiante", **cambios: Any) -> dict[str, Any]:
    """Los claims de un usuario nuevo del panel de Clerk (sin `external_id`)."""
    claims: dict[str, Any] = {
        "sub": "user_nuevo",
        "external_id": None,
        "rol": rol,
        "email": "ana.paz@unac.edu.pe",
        "email_verified": True,
        "nombres": "Ana María",
        "apellidos": "Paz Rojas",
        **cambios,
    }
    return {k: v for k, v in claims.items() if v is not ...}


async def _get(ruta: str, claims: dict[str, Any]) -> Response:
    app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1{ruta}")
    finally:
        app.dependency_overrides.clear()


async def _yo(claims: dict[str, Any]) -> Response:
    return await _get("/yo", claims)


async def _conteos(session: AsyncSession) -> tuple[int, ...]:
    """Personas, usuarios, roles de usuario, estudiantes, docentes y deudas."""
    return tuple(
        [
            await session.scalar(select(func.count()).select_from(t)) or 0
            for t in (Persona, Usuario, UsuarioRol, Estudiante, Docente, Deuda)
        ]
    )


async def _plan_2026(session: AsyncSession) -> int:
    return (
        await session.execute(
            select(PlanEstudios.id).where(
                PlanEstudios.vigente_desde == "2026A", PlanEstudios.estado == "vigente"
            )
        )
    ).scalar_one()


# --- Cuentas que ya existían (con external_id): nada cambia ---


async def test_externo_sin_metadata_sigue_entrando(bd: AsyncSession):
    alejandra = (await personas_demo(bd))["estudiante"]
    await enlazar_usuario(
        bd, alejandra.id, "user_a", "estudiante", await estructura.organizacion_raiz(bd)
    )
    await bd.commit()
    antes = await _conteos(bd)
    r = await _yo({"sub": "user_a", "external_id": str(alejandra.id)})
    assert r.status_code == 200 and r.json()["roles"] == ["estudiante"]
    assert await _conteos(bd) == antes


@pytest.mark.parametrize("vacio", [None, ""])
async def test_externo_vacio_cuenta_como_sin_external_id(bd: AsyncSession, vacio: Any):
    r = await _yo(_claims(external_id=vacio, rol=...))
    assert r.status_code == 403 and r.json() == PROHIBIDO


async def test_externo_con_rol_igual_pasa_y_distinto_da_403(bd: AsyncSession):
    alejandra = (await personas_demo(bd))["estudiante"]
    await enlazar_usuario(
        bd, alejandra.id, "user_a", "estudiante", await estructura.organizacion_raiz(bd)
    )
    await bd.commit()
    base = {"sub": "user_a", "external_id": str(alejandra.id)}
    assert (await _yo({**base, "rol": "estudiante"})).status_code == 200
    assert (await _yo({**base, "rol": "docente"})).status_code == 403
    # `admin` y una lista cuentan como sin rol: la cuenta actual sigue entrando.
    for sin_rol in ("admin", ["docente"]):
        assert (await _yo({**base, "rol": sin_rol})).status_code == 200


async def test_externo_no_crea_aunque_traiga_rol_y_correo(bd: AsyncSession):
    # Una persona sembrada sin cuenta: con `external_id` nunca se enlaza ni se crea.
    alejandra = (await personas_demo(bd))["estudiante"]
    antes = await _conteos(bd)
    r = await _yo(_claims(external_id=str(alejandra.id)))
    assert r.status_code == 403
    assert await _conteos(bd) == antes


# --- Alta ---


@pytest.mark.parametrize(
    ("fecha", "periodo", "codigo", "vence"),
    [
        # En curso: el plazo ya pasó, la deuda vence a los 7 días.
        (date(2026, 12, 3), "2026B", "2615210301", date(2026, 12, 10)),
        # Vacaciones: el siguiente, y vence al cerrar su plazo.
        (date(2027, 1, 10), "2027A", "2715210301", date(2027, 3, 26)),
    ],
)
async def test_alta_estudiante(
    bd: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    fecha: date,
    periodo: str,
    codigo: str,
    vence: date,
):
    monkeypatch.setattr(settings, "fecha_demo", fecha)
    antes = await _conteos(bd)
    r = await _yo(_claims())
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo == {
        "persona_id": cuerpo["persona_id"],
        "nombres": "Ana María",
        "apellido_paterno": "Paz",
        "apellido_materno": "Rojas",
        "correo": "ana.paz@unac.edu.pe",
        "roles": ["estudiante"],
    }
    est = await bd.get_one(Estudiante, cuerpo["persona_id"])
    ingreso = await bd.scalar(
        select(Periodo.codigo).where(Periodo.id == est.periodo_ingreso_id)
    )
    assert (est.codigo, est.plan_id, ingreso) == (
        codigo,
        await _plan_2026(bd),
        periodo,
    )
    assert await matricula._ciclo(bd, est, est.periodo_ingreso_id) == 1
    (deuda,) = await _deudas_de(bd, est.persona_id)
    assert (deuda.periodo_id, deuda.codigo_pago, deuda.vence_el) == (
        est.periodo_ingreso_id,
        f"{codigo}-{periodo[2:]}-0001",
        vence,
    )
    assert est.sede_id == await estructura.sede_id(bd)
    usuario = await bd.scalar(
        select(Usuario).where(Usuario.persona_id == est.persona_id)
    )
    assert usuario and usuario.clerk_user_id == "user_nuevo"
    rol = await bd.scalar(
        select(Rol.nombre)
        .join(UsuarioRol, UsuarioRol.rol_id == Rol.id)
        .where(UsuarioRol.usuario_id == usuario.id)
    )
    assert rol == "estudiante"
    despues = await _conteos(bd)
    assert despues == tuple(
        a + n for a, n in zip(antes, (1, 1, 1, 1, 0, 1), strict=True)
    )
    assert (
        await bd.scalar(
            select(func.count())
            .select_from(Matricula)
            .where(Matricula.estudiante_id == est.persona_id)
        )
        == 0
    )
    # El segundo ingreso no duplica nada.
    assert (await _yo(_claims())).status_code == 200
    assert await _conteos(bd) == despues


async def test_alta_docente(bd: AsyncSession):
    r = await _yo(_claims("docente", email="Luis.Soto@UNAC.edu.pe", apellidos="Soto"))
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["roles"] == ["docente"]
    assert cuerpo["correo"] == "luis.soto@unac.edu.pe"
    assert (cuerpo["apellido_paterno"], cuerpo["apellido_materno"]) == ("Soto", "")
    docente = await bd.get_one(Docente, cuerpo["persona_id"])
    assert docente.grado == "Lic."
    assert docente.departamento_id == await estructura.departamento_id(bd)
    secciones = (
        select(func.count())
        .select_from(Seccion)
        .where(Seccion.docente_id == docente.persona_id)
    )
    assert await bd.scalar(secciones) == 0
    assert await bd.get(Estudiante, docente.persona_id) is None
    assert (await _get("/docente/inicio", _claims("docente"))).status_code == 200


@pytest.mark.parametrize("texto", ["true", "True"])
async def test_correo_verificado_como_texto(bd: AsyncSession, texto: str):
    r = await _yo(_claims(email_verified=texto))
    assert r.status_code == (200 if texto == "true" else 403)


async def test_nombres_faltantes_usan_el_correo(bd: AsyncSession):
    r = await _yo(_claims(nombres="{{user.first_name}}", apellidos=None))
    assert r.status_code == 200
    assert r.json()["nombres"] == "ana.paz"


async def test_apellidos_se_parten_en_la_primera_palabra_y_se_recortan(
    bd: AsyncSession,
):
    r = await _yo(_claims(apellidos="  De  la Cruz   Soto ", nombres="N" * 300))
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["apellido_paterno"], cuerpo["apellido_materno"]) == (
        "De",
        "la Cruz   Soto",
    )
    assert cuerpo["nombres"] == "N" * 100


@pytest.mark.parametrize("malo", ["Ana\x00", "\x00", "A\x00na", "Ana\nPaz", "\ud800"])
@pytest.mark.parametrize(
    "campos", [["nombres"], ["apellidos"], ["nombres", "apellidos"]]
)
@pytest.mark.parametrize("rol", ["estudiante", "docente"])
async def test_control_en_nombres_o_apellidos_da_403_y_no_crea(
    bd: AsyncSession, malo: str, campos: list[str], rol: str
):
    antes = await _conteos(bd)
    r = await _yo(_claims(rol, **{c: malo for c in campos}))
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes


# --- Sin rol, rol inválido, sin sub ---


@pytest.mark.parametrize(
    "rol",
    [
        ...,
        None,
        "",
        "admin",
        "Estudiante",
        ["estudiante"],
        1,
        "{{user.public_metadata.rol}}",
    ],
)
async def test_sin_rol_no_entra_ni_crea(bd: AsyncSession, rol: Any):
    antes = await _conteos(bd)
    r = await _yo(_claims(rol))
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes


@pytest.mark.parametrize("sub", [..., None, "", 7])
async def test_sin_rol_sin_sub(bd: AsyncSession, sub: Any):
    antes = await _conteos(bd)
    assert (await _yo(_claims(sub=sub))).status_code == 403
    assert await _conteos(bd) == antes


# --- Correo ---


@pytest.mark.parametrize(
    "verificado", [False, ..., "false", None, "", "1", 1, ["true"]]
)
async def test_correo_no_verificado_no_entra_ni_crea(bd: AsyncSession, verificado: Any):
    antes = await _conteos(bd)
    r = await _yo(_claims(email_verified=verificado))
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes


@pytest.mark.parametrize(
    "correo",
    [
        ...,
        None,
        "",
        "ana@gmail.com",
        "ana@unac.edu.pe.evil.com",
        "ana@evil.com@unac.edu.pe",
        "@unac.edu.pe",
        "ana@sub.unac.edu.pe",
        "a na@unac.edu.pe",
        "{{user.primary_email_address}}",
        ["ana@unac.edu.pe"],
        "\u212aaren@unac.edu.pe",  # signo Kelvin: `.lower()` lo volvería «k»
    ],
)
async def test_correo_fuera_de_dominio_no_entra_ni_crea(bd: AsyncSession, correo: Any):
    antes = await _conteos(bd)
    r = await _yo(_claims(email=correo))
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes


@pytest.mark.parametrize("rol", ["estudiante", "docente"])
async def test_correo_existente(bd: AsyncSession, rol: str):
    villanueva = (await personas_demo(bd))["docente"]
    antes_persona = (
        villanueva.nombres,
        villanueva.apellido_paterno,
        villanueva.correo,
    )
    antes = await _conteos(bd)
    r = await _yo(
        _claims(rol, email=villanueva.correo.replace("@unac.edu.pe", "@UNAC.EDU.PE"))
    )
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes
    await bd.refresh(villanueva)
    assert (
        villanueva.nombres,
        villanueva.apellido_paterno,
        villanueva.correo,
    ) == antes_persona
    assert (
        await bd.scalar(select(Usuario).where(Usuario.persona_id == villanueva.id))
        is None
    )


async def test_correo_de_cuenta_recreada_da_403_hasta_borrar_el_registro(
    bd: AsyncSession,
):
    assert (await _yo(_claims())).status_code == 200
    antes = await _conteos(bd)
    assert (await _yo(_claims(sub="user_recreado"))).status_code == 403
    assert await _conteos(bd) == antes


async def test_alta_fallida_por_unique_da_403_y_no_deja_nada(
    bd: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    async def choca(*_: Any, **__: Any) -> int:
        raise IntegrityError("insert", {}, Exception("unique"))

    monkeypatch.setattr(primer_ingreso.matricula, "crear_estudiante", choca)
    antes = await _conteos(bd)
    assert (await _yo(_claims())).status_code == 403
    assert await _conteos(bd) == antes


async def test_sin_codigos_libres_da_503_y_no_deja_nada(
    bd: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    async def lleno(*_: Any, **__: Any) -> int:
        raise SinCodigoLibre

    monkeypatch.setattr(primer_ingreso.matricula, "crear_estudiante", lleno)
    antes = await _conteos(bd)
    assert (await _yo(_claims())).status_code == 503
    assert await _conteos(bd) == antes


# --- La deuda del alta ---


async def _deudas_de(session: AsyncSession, persona_id: int) -> list[Deuda]:
    consulta = select(Deuda).where(Deuda.persona_id == persona_id)
    return list(await session.scalars(consulta))


async def test_primer_ingreso_crea_la_deuda_y_ignora_un_monto_del_claim(
    bd: AsyncSession,
):
    r = await _yo(_claims(monto=1, monto_centimos=1, amount=1, deuda=0))
    assert r.status_code == 200
    (deuda,) = await _deudas_de(bd, r.json()["persona_id"])
    assert deuda.codigo_pago == "2615210301-26B-0001"
    assert (deuda.monto_centimos, deuda.moneda) == (12000, "pen")
    assert (await _get("/estudiante/deuda", _claims())).json()["deuda_pendiente"]
    # Un segundo ingreso no emite otra.
    assert (await _yo(_claims())).status_code == 200
    assert len(await _deudas_de(bd, r.json()["persona_id"])) == 1


async def test_codigo_de_pago_ocupado_por_otra_persona_da_403_y_no_crea(
    bd: AsyncSession,
):
    ajena = await identidad.crear_persona(bd, "Eva", "Gil", "", "eva.gil@unac.edu.pe")
    periodo = await programacion.periodo_de_ingreso(bd)
    assert periodo
    await pagos.emitir_derecho_de_matricula(
        bd, ajena.id, "2615210301", periodo, date(2026, 12, 10)
    )
    await bd.commit()
    antes = await _conteos(bd)
    assert (await _yo(_claims())).status_code == 403
    assert await _conteos(bd) == antes
    assert (
        await bd.scalar(
            select(Estudiante.persona_id).where(Estudiante.codigo == "2615210301")
        )
        is None
    )


# --- Revocar y cambiar de rol ---


async def test_revocado(bd: AsyncSession):
    assert (await _yo(_claims())).status_code == 200
    antes = await _conteos(bd)
    for sin_rol in (..., None, "", "admin"):
        r = await _yo(_claims(sin_rol))
        assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes
    # Al reponer la metadata vuelve con el mismo registro.
    assert (await _yo(_claims())).status_code == 200
    assert await _conteos(bd) == antes


async def test_rol_cambiado(bd: AsyncSession):
    assert (await _yo(_claims())).status_code == 200
    antes = await _conteos(bd)
    r = await _yo(_claims("docente"))
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes


async def test_ambos_roles_dan_403(bd: AsyncSession):
    persona_id = (await _yo(_claims())).json()["persona_id"]
    bd.add(
        Docente(
            persona_id=persona_id,
            grado="Lic.",
            departamento_id=await estructura.departamento_id(bd),
        )
    )
    await enlazar_usuario(
        bd, persona_id, "user_nuevo", "docente", await estructura.organizacion_raiz(bd)
    )
    await bd.commit()
    for rol in ("estudiante", "docente"):
        assert (await _yo(_claims(rol))).status_code == 403


# --- Concurrencia ---


async def test_primer_ingreso_doble_deja_una_sola_deuda(bd: AsyncSession):
    uno, dos = await asyncio.gather(_yo(_claims()), _yo(_claims()))
    assert uno.status_code == dos.status_code == 200
    assert uno.json() == dos.json()
    cuentas = await bd.scalar(
        select(func.count())
        .select_from(Usuario)
        .where(Usuario.clerk_user_id == "user_nuevo")
    )
    personas = await bd.scalar(
        select(func.count())
        .select_from(Persona)
        .where(Persona.correo == "ana.paz@unac.edu.pe")
    )
    assert (cuentas, personas) == (1, 1)
    assert len(await _deudas_de(bd, uno.json()["persona_id"])) == 1


async def test_doble_ingreso_de_dos_cuentas_da_codigos_distintos(bd: AsyncSession):
    a, b = await asyncio.gather(
        _yo(_claims(sub="user_a1", email="a1@unac.edu.pe")),
        _yo(_claims(sub="user_a2", email="a2@unac.edu.pe")),
    )
    assert a.status_code == b.status_code == 200
    codigos = (
        await bd.scalars(
            select(Estudiante.codigo).where(
                Estudiante.persona_id.in_(
                    [a.json()["persona_id"], b.json()["persona_id"]]
                )
            )
        )
    ).all()
    assert sorted(codigos) == ["2615210301", "2615210302"]


# --- Sin periodo ---


async def test_primer_ingreso_sin_periodo_de_matricula_da_503_y_no_crea(
    bd: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2030, 1, 1))
    antes = await _conteos(bd)
    r = await _yo(_claims("estudiante"))
    assert r.status_code == 503
    assert r.json() == {"detail": "No hay una matrícula abierta. Inténtalo más tarde."}
    assert await _conteos(bd) == antes


async def test_primer_ingreso_sin_concepto_da_503_y_no_crea(
    bd: AsyncSession,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
):
    # La migración de la sesión (`fileConfig`) apaga los loggers ya creados.
    monkeypatch.setattr(primer_ingreso._log, "disabled", False)
    renombrar = update(ConceptoPago).where(
        ConceptoPago.nombre.in_((pagos.DERECHO_DE_MATRICULA, "Pausado"))
    )
    await bd.execute(renombrar.values(nombre="Pausado"))
    await bd.commit()
    try:
        antes = await _conteos(bd)
        r = await _yo(_claims())
        assert r.status_code == 503
        assert r.json() == {
            "detail": "No hay una matrícula abierta. Inténtalo más tarde."
        }
        assert "sin el concepto de matrícula" in caplog.text
        assert await _conteos(bd) == antes
    finally:
        await bd.execute(
            update(ConceptoPago)
            .where(ConceptoPago.nombre == "Pausado")
            .values(nombre=pagos.DERECHO_DE_MATRICULA)
        )
        await bd.commit()


async def test_sin_periodo_el_docente_entra(
    bd: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2030, 1, 1))
    r = await _yo(_claims("docente"))
    assert r.status_code == 200 and r.json()["roles"] == ["docente"]


# --- Solo /yo crea ---


async def test_estudiante_nuevo_sin_matricula(bd: AsyncSession):
    assert (await _yo(_claims())).status_code == 200
    r = await _get("/estudiante/inicio", _claims())
    assert r.status_code == 200 and r.json()["matricula"] is None
    plan = await _plan_2026(bd)
    rutas = [
        "/estudiante/cursos",
        "/estudiante/calificaciones",
        "/estudiante/merito",
        "/estudiante/plan-academico",
        f"/estudiante/planes/{plan}",
        "/estudiante/material",
        "/estudiante/asistencia",
        "/estudiante/horario/excel",
        "/estudiante/merito/2026B/reconocimiento",
        "/matricula",
        "/matricula/2026B/constancia",
    ]
    for ruta in rutas:
        assert (await _get(ruta, _claims())).status_code < 500, ruta


@pytest.mark.parametrize(
    "ruta", ["/estudiante/inicio", "/docente/inicio", "/matricula"]
)
async def test_otros_endpoints_no_crean(bd: AsyncSession, ruta: str):
    antes = await _conteos(bd)
    r = await _get(ruta, _claims())
    assert r.status_code == 403 and r.json() == PROHIBIDO
    assert await _conteos(bd) == antes
