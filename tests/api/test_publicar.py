from datetime import date, datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import LIMA
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.models import Acta, Calificacion, Evaluacion
from app.modules.evaluacion.service import alumnos_con_notas
from app.modules.programacion.models import Seccion

pytestmark = pytest.mark.anyio

PUBLICADA = "La unidad ya está publicada."
VENCIDA = "La unidad venció: ya no se puede publicar."
NO_VIGENTE = "Solo se puede publicar la unidad vigente."
CASTILLO = "2315210411"  # 9, 10, 8 y sin U4


async def _pedir(
    claims: dict[str, str] | None,
    seccion_id: int,
    unidad: int | None = None,
    notas: list[dict[str, Any]] | None = None,
) -> Response:
    """`POST` de publicar la unidad; con `notas`, `PUT`; si no, `GET` de las notas."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    base = f"/api/v1/secciones/{seccion_id}"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if unidad is not None:
                return await ac.post(f"{base}/unidades/{unidad}/publicar")
            if notas is not None:
                return await ac.put(f"{base}/notas", json={"notas": notas})
            return await ac.get(f"{base}/notas")
    finally:
        app.dependency_overrides.clear()


async def _completar(claims: dict[str, str], seccion_id: int) -> None:
    """Le pone nota de la U4 a quien no la tiene en el seed."""
    leida = (await _pedir(claims, seccion_id)).json()
    celdas = [
        {"detalle_id": a["detalle_id"], "codigo": "P1U4", "nota": 12}
        for a in leida["alumnos"]
        if a["notas"]["P1U4"] is None
    ]
    assert celdas
    assert (await _pedir(claims, seccion_id, notas=celdas)).status_code == 200


def _celda(cuerpo: dict[str, Any], codigo: str, nota: int) -> dict[str, Any]:
    detalle = cuerpo["alumnos"][0]["detalle_id"]
    return {"detalle_id": detalle, "codigo": codigo, "nota": nota}


def _alumno(cuerpo: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(a for a in cuerpo["alumnos"] if a["codigo"] == codigo)


async def _publicadas(session: AsyncSession, seccion_id: int) -> dict[str, bool]:
    session.expire_all()
    filas = await session.execute(
        select(Evaluacion.codigo, Evaluacion.publicada_en).where(
            Evaluacion.seccion_id == seccion_id
        )
    )
    return {codigo: publicada is not None for codigo, publicada in filas}


async def test_publica_la_unidad_completa_y_la_deja_bloqueada_y_auditada(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    await _completar(cuentas[1], seccion)
    r = await _pedir(cuentas[1], seccion, unidad=4)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    u4 = cuerpo["unidades"][3]
    assert (u4["publicada"], u4["publicada_en"] is not None) == (True, True)
    assert not any(e["editable"] for e in cuerpo["evaluaciones"])
    assert cuerpo["acta_cerrada"] is False
    assert (await _publicadas(sesion_demo, seccion))["P1U4"] is True
    assert (await _pedir(cuentas[1], seccion)).json() == cuerpo

    entradas = (
        await sesion_demo.scalars(
            select(Auditoria)
            .where(Auditoria.tabla == "seccion", Auditoria.registro_id == seccion)
            .order_by(Auditoria.id)
        )
    ).all()
    assert entradas[-1].accion == "actualizar"
    assert entradas[-1].cambios == {
        "publicacion": {
            "antes": None,
            "despues": {"unidad": 4, "evaluaciones": ["P1U4"]},
        }
    }


async def test_tras_publicar_ya_no_se_cambian_notas_ni_formula(
    cuentas: Any, seccion: int
):
    await _completar(cuentas[1], seccion)
    assert (await _pedir(cuentas[1], seccion, unidad=4)).status_code == 200
    leida = (await _pedir(cuentas[1], seccion)).json()
    celda = {
        "detalle_id": leida["alumnos"][0]["detalle_id"],
        "codigo": "P1U4",
        "nota": 1,
    }
    r = await _pedir(cuentas[1], seccion, notas=[celda])
    assert r.status_code == 409

    app.dependency_overrides[claims_del_token] = lambda: cuentas[1]
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            ruta = f"/api/v1/secciones/{seccion}/formula"
            formula = (await ac.get(ruta)).json()
            assert formula["bloqueada"] is True
            cuerpo = [
                {"codigo": e["codigo"], "peso": e["peso"]}
                for e in formula["evaluaciones"]
            ]
            assert (
                await ac.put(ruta, json={"evaluaciones": cuerpo})
            ).status_code == 409
    finally:
        app.dependency_overrides.clear()


async def test_publica_con_notas_faltantes_y_estas_cuentan_0(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    faltan = sum(a["notas"]["P1U4"] is None for a in leida["alumnos"])
    assert faltan > 1
    assert [u["notas_faltantes"] for u in leida["unidades"]] == [0, 0, 0, faltan]
    assert _alumno(leida, CASTILLO)["prom_final"] == 7  # (9 + 10 + 8 + 0) / 4

    r = await _pedir(cuentas[1], seccion, unidad=4)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["unidades"][3]["publicada_en"] is not None
    assert cuerpo["unidades"][3]["notas_faltantes"] == faltan
    assert _alumno(cuerpo, CASTILLO)["notas"]["P1U4"] is None  # sigue en blanco
    assert _alumno(cuerpo, CASTILLO)["prom_final"] == 7  # (9 + 10 + 8 + 0) / 4
    assert (await _publicadas(sesion_demo, seccion))["P1U4"] is True


async def test_unidad_publicada_con_una_evaluacion_sin_nota_cuenta_solo_esa_en_0(
    seccion: int, sesion_demo: AsyncSession, villanueva: int
):
    """U4 con dos evaluaciones (P1U4 y EF), de 25 cada una, publicada: Castillo tiene
    P1U4 = 12 y a EF le falta. La nota que está cuenta y la que falta vale 0."""
    sesion_demo.add(
        Evaluacion(
            seccion_id=seccion,
            codigo="EF",
            nombre="Examen final",
            peso=25,
            unidad_numero=4,
        )
    )
    await sesion_demo.flush()
    try:
        sin_notas = await alumnos_con_notas(sesion_demo, villanueva, seccion)
        detalle = next(a.detalle_id for a in sin_notas.alumnos if a.codigo == CASTILLO)
        p1u4 = await sesion_demo.scalar(
            select(Evaluacion.id).where(
                Evaluacion.seccion_id == seccion, Evaluacion.codigo == "P1U4"
            )
        )
        assert p1u4
        sesion_demo.add(Calificacion(evaluacion_id=p1u4, detalle_id=detalle, nota=12))
        await sesion_demo.flush()
        await sesion_demo.execute(
            update(Evaluacion)
            .where(Evaluacion.seccion_id == seccion, Evaluacion.unidad_numero == 4)
            .values(publicada_en=datetime.now(LIMA))
        )
        publicada = await alumnos_con_notas(sesion_demo, villanueva, seccion)
    finally:
        await sesion_demo.rollback()
    castillo = next(a for a in publicada.alumnos if a.codigo == CASTILLO)
    assert castillo.unidades[3].nota is None  # la unidad sigue en blanco
    assert castillo.promedio == 8  # (9 + 10 + 8 + 12 + 0) / 5 = 7,8; sin la rama, 5


async def test_publicar_dos_veces_o_una_unidad_vencida_responde_409(
    cuentas: Any, seccion: int
):
    await _completar(cuentas[1], seccion)
    assert (await _pedir(cuentas[1], seccion, unidad=4)).status_code == 200
    for unidad in (4, 1, 2, 3):  # la U4 ya publicada y las U1 a U3 del seed
        r = await _pedir(cuentas[1], seccion, unidad=unidad)
        assert (r.status_code, r.json()) == (409, {"detail": PUBLICADA})


async def test_una_unidad_vencida_sin_publicar_ya_no_se_publica(
    cuentas: Any, seccion: int, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))  # venció la U4
    r = await _pedir(cuentas[1], seccion, unidad=4)
    assert (r.status_code, r.json()) == (409, {"detail": VENCIDA})


async def test_solo_se_publica_la_unidad_vigente(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    """Con U1 a U3 sin publicar y antes de que venza la U1, solo la U1 es la vigente."""
    limite = date.fromisoformat(
        (await _pedir(cuentas[1], seccion)).json()["unidades"][0]["limite"]
    )
    await sesion_demo.execute(
        update(Evaluacion)
        .where(Evaluacion.seccion_id == seccion)
        .values(publicada_en=None)
    )
    await sesion_demo.commit()
    monkeypatch.setattr(settings, "fecha_demo", limite - timedelta(days=1))
    r = await _pedir(cuentas[1], seccion, unidad=4)
    assert (r.status_code, r.json()) == (
        409,
        {"detail": NO_VIGENTE},
    )
    assert not any((await _publicadas(sesion_demo, seccion)).values())


async def test_publicar_la_u1_temprano_no_cambia_la_vigente_ni_abre_la_u2(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    limite = date.fromisoformat(
        (await _pedir(cuentas[1], seccion)).json()["unidades"][0]["limite"]
    )
    await sesion_demo.execute(
        update(Evaluacion)
        .where(Evaluacion.seccion_id == seccion)
        .values(publicada_en=None)
    )
    await sesion_demo.commit()

    def editables(cuerpo: dict[str, Any]) -> list[str]:
        return [e["codigo"] for e in cuerpo["evaluaciones"] if e["editable"]]

    monkeypatch.setattr(settings, "fecha_demo", limite - timedelta(days=3))
    antes = (await _pedir(cuentas[1], seccion)).json()
    assert editables(antes) == ["P1U1"]
    cuerpo = (await _pedir(cuentas[1], seccion, unidad=1)).json()
    assert cuerpo["unidades"][0]["publicada_en"] is not None
    # La U1 sigue siendo la vigente: publicada, y la U2 todavía no le toca.
    assert editables(cuerpo) == []
    r = await _pedir(cuentas[1], seccion, unidad=2)
    assert (r.status_code, r.json()) == (409, {"detail": NO_VIGENTE})
    celda = _celda(cuerpo, "P1U2", 10)
    r = await _pedir(cuentas[1], seccion, notas=[celda])
    assert r.status_code == 409

    monkeypatch.setattr(settings, "fecha_demo", limite + timedelta(days=1))
    cuerpo = (await _pedir(cuentas[1], seccion)).json()
    assert editables(cuerpo) == ["P1U2"]


async def test_unidad_fuera_de_rango_422_y_sin_evaluaciones_409(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    for unidad in (0, 5):
        assert (await _pedir(cuentas[1], seccion, unidad=unidad)).status_code == 422
    modelo = await sesion_demo.get_one(Seccion, seccion)
    vacia = Seccion(
        periodo_id=modelo.periodo_id,
        curso_id=modelo.curso_id,
        codigo="99S",
        docente_id=modelo.docente_id,
        cupo=10,
    )
    sesion_demo.add(vacia)
    await sesion_demo.commit()
    try:
        r = await _pedir(cuentas[1], vacia.id, unidad=4)
    finally:
        await sesion_demo.delete(vacia)
        await sesion_demo.commit()
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "La unidad no tiene evaluaciones."},
    )


async def test_seccion_ajena_y_estudiante_403_y_sin_token_401(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != int(cuentas[1]["external_id"]))
    )
    assert ajena is not None
    for seccion_id in (ajena, 999_999):
        assert (await _pedir(cuentas[1], seccion_id, unidad=4)).status_code == 403
    assert (await _pedir(cuentas[0], seccion, unidad=4)).status_code == 403
    assert (await _pedir(None, seccion, unidad=4)).status_code == 401


async def test_al_vencer_la_u4_el_acta_se_cierra_sola_una_vez_y_queda_auditada(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    antes = await _pedir(cuentas[1], seccion)
    assert antes.json()["acta_cerrada"] is False
    assert await sesion_demo.get(Acta, seccion) is None

    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    for _ in range(2):  # la segunda lectura no duplica nada
        cuerpo = (await _pedir(cuentas[1], seccion)).json()
        assert cuerpo["acta_cerrada"] is True
        assert not any(e["editable"] for e in cuerpo["evaluaciones"])

    sesion_demo.expire_all()
    acta = await sesion_demo.get_one(Acta, seccion)
    assert acta.cerrada_por is None
    assert acta.cerrada_en == datetime(2026, 12, 18, 23, 59, tzinfo=LIMA)
    entradas = (
        await sesion_demo.scalars(
            select(Auditoria).where(
                Auditoria.tabla == "acta", Auditoria.registro_id == seccion
            )
        )
    ).all()
    assert [(e.accion, e.usuario_id) for e in entradas] == [("crear", None)]
