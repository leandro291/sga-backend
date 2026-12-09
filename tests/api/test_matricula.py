from collections.abc import AsyncIterator
from typing import Any, NamedTuple

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.identidad.models import Usuario
from app.modules.identidad.service import enlazar_usuario
from app.modules.matricula.models import (
    DetalleMatricula,
    DetalleMatriculaGrupo,
    Estudiante,
    Matricula,
)
from app.modules.programacion.models import Grupo, Periodo, Seccion
from app.seed import datos
from app.seed.clerk import organizacion_raiz, personas_demo

pytestmark = pytest.mark.anyio


class Escena(NamedTuple):
    alejandra: dict[str, str]
    docente: dict[str, str]
    otro: dict[str, str]  # otro alumno de la cohorte 2024B, sin matrícula 2027A
    borrador: int  # la matrícula 2027A de Alejandra
    anterior: int  # su matrícula 2026B


async def _id_de(session: AsyncSession, numero: str) -> int:
    fila = select(Matricula.id).where(Matricula.numero == numero)
    return (await session.execute(fila)).scalar_one()


async def _detalles(session: AsyncSession, matricula_id: int) -> dict[int, set[int]]:
    """Sección → sus grupos, de cada detalle de la matrícula."""
    filas = await session.execute(
        select(DetalleMatricula.seccion_id, DetalleMatriculaGrupo.grupo_id)
        .outerjoin(
            DetalleMatriculaGrupo,
            DetalleMatriculaGrupo.detalle_id == DetalleMatricula.id,
        )
        .where(DetalleMatricula.matricula_id == matricula_id)
    )
    detalles: dict[int, set[int]] = {}
    for seccion_id, grupo_id in filas:
        detalles.setdefault(seccion_id, set())
        if grupo_id is not None:
            detalles[seccion_id].add(grupo_id)
    return detalles


async def _borrar_detalles(session: AsyncSession, matriculas: Any) -> None:
    """Borra los detalles (y sus grupos) de `matriculas`: ids o un SELECT de ids."""
    de_ellas = select(DetalleMatricula.id).where(
        DetalleMatricula.matricula_id.in_(matriculas)
    )
    await session.execute(
        delete(DetalleMatriculaGrupo).where(
            DetalleMatriculaGrupo.detalle_id.in_(de_ellas)
        )
    )
    await session.execute(
        delete(DetalleMatricula).where(DetalleMatricula.matricula_id.in_(matriculas))
    )


@pytest.fixture
async def escena(sesion_demo: AsyncSession) -> AsyncIterator[Escena]:
    """Enlaza las cuentas y, al terminar, restaura el borrador 2027A de Alejandra,
    los estados de sus matrículas y borra las matrículas y la auditoría nuevas."""
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    alejandra, villanueva = personas["estudiante"], personas["docente"]
    otro = await sesion_demo.scalar(
        select(func.min(Estudiante.persona_id)).where(
            Estudiante.periodo_ingreso_id
            == select(Periodo.id).where(Periodo.codigo == "2024B").scalar_subquery(),
            Estudiante.persona_id != alejandra.id,
        )
    )
    assert otro is not None
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await enlazar_usuario(sesion_demo, otro, "user_o", "estudiante", raiz)
    await sesion_demo.commit()
    borrador = await _id_de(sesion_demo, datos.NUMEROS_ALEJANDRA["2027A"])
    anterior = await _id_de(sesion_demo, datos.NUMEROS_ALEJANDRA["2026B"])
    original = await _detalles(sesion_demo, borrador)
    ultima_matricula = await sesion_demo.scalar(select(func.max(Matricula.id)))
    ultima_auditoria = await sesion_demo.scalar(select(func.max(Auditoria.id))) or 0

    yield Escena(
        {"sub": "user_a", "external_id": str(alejandra.id)},
        {"sub": "user_d", "external_id": str(villanueva.id)},
        {"sub": "user_o", "external_id": str(otro)},
        borrador,
        anterior,
    )

    for matricula_id, estado in ((borrador, "borrador"), (anterior, "completado")):
        await sesion_demo.execute(
            update(Matricula).where(Matricula.id == matricula_id).values(estado=estado)
        )
    nuevas = select(Matricula.id).where(Matricula.id > ultima_matricula)
    await _borrar_detalles(sesion_demo, nuevas)
    await sesion_demo.execute(delete(Matricula).where(Matricula.id > ultima_matricula))
    if await _detalles(sesion_demo, borrador) != original:
        await _borrar_detalles(sesion_demo, [borrador])
        for seccion_id, grupos in original.items():
            detalle = DetalleMatricula(matricula_id=borrador, seccion_id=seccion_id)
            sesion_demo.add(detalle)
            await sesion_demo.flush()
            sesion_demo.add_all(
                DetalleMatriculaGrupo(detalle_id=detalle.id, grupo_id=g) for g in grupos
            )
    await sesion_demo.execute(delete(Auditoria).where(Auditoria.id > ultima_auditoria))
    await sesion_demo.commit()


async def _pedir(
    claims: dict[str, str] | None, secciones: list[int] | None = None
) -> Response:
    """GET o, con `secciones`, PUT /matricula; el token se reemplaza por `claims`."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if secciones is None:
                return await ac.get("/api/v1/matricula")
            return await ac.put("/api/v1/matricula", json={"secciones": secciones})
    finally:
        app.dependency_overrides.clear()


def _curso(matricula: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(c for c in matricula["cursos"] if c["codigo"] == codigo)


async def _estado(session: AsyncSession, matricula_id: int, estado: str) -> None:
    await session.execute(
        update(Matricula).where(Matricula.id == matricula_id).values(estado=estado)
    )
    await session.commit()


async def test_lista_de_alejandra(escena: Escena):
    r = await _pedir(escena.alejandra)

    assert r.status_code == 200
    m = r.json()
    cabecera = {k: v for k, v in m.items() if k != "cursos"}
    assert cabecera == {
        "periodo": "2027A",
        "plazo_inicio": "2027-03-15",
        "plazo_fin": "2027-03-26",
        "plan": "Plan de estudios 2023",
        "sede": "Callao",
        "deuda_pendiente": True,
        "numero": "52-1068204",
        "estado": "borrador",
    }
    cursos = m["cursos"]
    orden = [(c["ciclo"], c["codigo"]) for c in cursos]
    assert len(cursos) == 35
    assert orden == sorted(orden)
    assert (cursos[0]["codigo"], cursos[-1]["codigo"]) == ("ISEE304", "ISEE1005")
    con_secciones = {c["codigo"] for c in cursos if c["secciones"]}
    assert con_secciones == {f"ISEE60{i}" for i in range(1, 6)} | {"ISEE6E1"}
    sin_secciones = {
        c["codigo"] for c in cursos if c["habilitado"] and not c["secciones"]
    }
    assert sin_secciones == {
        "ISEE304",
        "ISEE406",
        "ISEE706",
        "ISEE8E1",
        "ISEE8E2",
        "ISEE904",
        "ISEE905",
        "ISEE1003",
    }
    assert sum(not c["habilitado"] for c in cursos) == 21
    elegidos = {c["codigo"] for c in cursos if c["elegida"] is not None}
    assert elegidos == {"ISEE601", "ISEE602", "ISEE603", "ISEE604"}
    isee601 = _curso(m, "ISEE601")
    assert [s["codigo"] for s in isee601["secciones"]] == ["01S", "02S"]
    assert isee601["elegida"] == isee601["secciones"][0]["id"]
    assert isee601["secciones"][0]["bloques"][0] == {
        "tipo": "T",
        "dia": 1,
        "inicio": "08:00:00",
        "fin": "09:40:00",
    }


async def test_sin_prerrequisito_aprobado_no_esta_habilitado(
    sesion_demo: AsyncSession, escena: Escena
):
    await _estado(sesion_demo, escena.anterior, "borrador")

    isee601 = _curso((await _pedir(escena.alejandra)).json(), "ISEE601")

    assert (isee601["habilitado"], isee601["secciones"]) == (False, [])
    assert isee601["requisitos"] == [{"codigo": "ISEE503", "aprobado": False}]


async def test_put_reemplaza_la_seccion_asigna_el_grupo_y_audita(
    sesion_demo: AsyncSession, escena: Escena
):
    antes = (await _pedir(escena.alejandra)).json()
    s01, s02 = (s["id"] for s in _curso(antes, "ISEE601")["secciones"])
    elegidas = [c["elegida"] for c in antes["cursos"] if c["elegida"]]
    nuevas = [s02 if s == s01 else s for s in elegidas]

    r = await _pedir(escena.alejandra, nuevas)

    assert r.status_code == 200
    assert _curso(r.json(), "ISEE601")["elegida"] == s02
    detalles = await _detalles(sesion_demo, escena.borrador)
    assert detalles.keys() == set(nuevas)
    grupo_90g = await sesion_demo.scalar(
        select(Grupo.id).where(Grupo.seccion_id == s02)
    )
    assert detalles[s02] == {grupo_90g}
    auditorias = (
        await sesion_demo.scalars(
            select(Auditoria).where(
                Auditoria.tabla == "matricula", Auditoria.registro_id == escena.borrador
            )
        )
    ).all()
    assert len(auditorias) == 1
    usuario = select(Usuario.id).where(
        Usuario.persona_id == int(escena.alejandra["external_id"])
    )
    assert auditorias[0].usuario_id == await sesion_demo.scalar(usuario)
    assert auditorias[0].accion == "actualizar"
    assert auditorias[0].cambios == {
        "secciones": {"antes": sorted(elegidas), "despues": sorted(nuevas)}
    }

    # Sin cambios no se audita otra vez.
    assert (await _pedir(escena.alejandra, nuevas)).status_code == 200
    contar = select(func.count()).where(Auditoria.registro_id == escena.borrador)
    assert await sesion_demo.scalar(contar.where(Auditoria.tabla == "matricula")) == 1


async def test_put_invalido(sesion_demo: AsyncSession, escena: Escena):
    antes = (await _pedir(escena.alejandra)).json()
    s01, s02 = (s["id"] for s in _curso(antes, "ISEE601")["secciones"])
    de_2026b = await sesion_demo.scalar(
        select(func.min(Seccion.id)).where(
            Seccion.periodo_id
            == select(Periodo.id).where(Periodo.codigo == "2026B").scalar_subquery()
        )
    )
    assert de_2026b is not None
    no_disponible = {"detail": "Esa sección no está disponible para ti."}

    r = await _pedir(escena.alejandra, [de_2026b])
    assert (r.status_code, r.json()) == (422, no_disponible)
    r = await _pedir(escena.alejandra, [s01, s02])
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Elige una sola sección por curso."},
    )

    await _estado(sesion_demo, escena.anterior, "borrador")  # ISEE601 sin habilitar
    r = await _pedir(escena.alejandra, [s01])
    assert (r.status_code, r.json()) == (422, no_disponible)

    await _estado(sesion_demo, escena.borrador, "completado")
    r = await _pedir(escena.alejandra, [s01])
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "La matrícula ya está completada."},
    )


async def test_estudiante_sin_matricula_la_crea_al_guardar(
    sesion_demo: AsyncSession, escena: Escena
):
    r = await _pedir(escena.otro)
    assert r.status_code == 200
    assert (r.json()["numero"], r.json()["estado"]) == (None, None)
    mayor = await sesion_demo.scalar(select(func.max(Matricula.numero)))
    assert mayor is not None

    r = await _pedir(escena.otro, [])

    assert r.status_code == 200
    numero = f"52-{int(mayor.removeprefix('52-')) + 1:07d}"
    assert (r.json()["numero"], r.json()["estado"]) == (numero, "borrador")
    creada = (
        await sesion_demo.execute(
            select(Matricula.id, Matricula.ciclo).where(Matricula.numero == numero)
        )
    ).one()
    assert creada.ciclo == 6  # ingresó en 2024B
    cambios = await sesion_demo.scalar(
        select(Auditoria.cambios).where(
            Auditoria.tabla == "matricula",
            Auditoria.registro_id == creada.id,
            Auditoria.accion == "crear",
        )
    )
    assert cambios == {"secciones": {"antes": None, "despues": []}}


async def test_permisos(escena: Escena):
    for secciones in (None, []):
        assert (await _pedir(escena.docente, secciones)).status_code == 403
        assert (await _pedir(None, secciones)).status_code == 401
