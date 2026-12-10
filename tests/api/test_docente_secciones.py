from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.main import app
from app.modules.programacion.models import Seccion

pytestmark = pytest.mark.anyio


async def _get(claims: dict[str, str] | None, ruta: str) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1{ruta}")
    finally:
        app.dependency_overrides.clear()


async def test_secciones_de_villanueva_con_alumnos_y_dias(cuentas: Any):
    r = await _get(cuentas[1], "/docente/secciones")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["periodo"] == {
        "codigo": "2026B",
        "inicio": "2026-08-31",
        "fin": "2026-12-19",
    }
    assert [
        (s["curso_codigo"], s["seccion"], s["alumnos"], s["dias"])
        for s in cuerpo["secciones"]
    ] == [
        ("ISEE302", "03S", 14, [5]),
        ("ISEE504", "01S", 22, [2, 3]),
        ("ISEE504", "02S", 22, [4]),
    ]
    assert cuerpo["secciones"][2]["curso_nombre"] == "Sistemas Digitales"


async def test_alumnos_de_isee504_02s_con_notas_faltas_y_resumen(
    cuentas: Any, secciones_2026b: dict[tuple[str, str], int]
):
    r = await _get(
        cuentas[1], f"/secciones/{secciones_2026b['ISEE504', '02S']}/alumnos"
    )
    assert r.status_code == 200
    cuerpo = r.json()
    alumnos = cuerpo["alumnos"]
    alejandra = next(a for a in alumnos if a["codigo"] == "2415210318")
    assert alejandra == {
        "codigo": "2415210318",
        "nombre": "Quispe Huamán, Alejandra",
        "unidades": [
            {"numero": 1, "nota": 13},
            {"numero": 2, "nota": 8},
            {"numero": 3, "nota": 12},
            {"numero": 4, "nota": None},
        ],
        "promedio": 11,
        "faltas": 2,
        "asistencia": 94,
    }
    # El resumen cuadra con las filas.
    resumen = cuerpo["resumen"]
    promedios = [a["promedio"] for a in alumnos if a["promedio"] is not None]
    assert resumen["alumnos"] == len(alumnos) == 22
    assert resumen["promedio_parcial"] == round(sum(promedios) / len(promedios), 1)
    media = sum(a["asistencia"] for a in alumnos) / len(alumnos)
    assert resumen["asistencia_promedio"] == round(media)
    assert (resumen["clases_registradas"], resumen["clases_programadas"]) == (27, 32)


async def test_seccion_ajena_o_inexistente_responde_403(
    cuentas: Any, sesion_demo: AsyncSession
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != int(cuentas[1]["external_id"]))
    )
    for seccion_id in (ajena, 999_999):
        r = await _get(cuentas[1], f"/secciones/{seccion_id}/alumnos")
        assert r.status_code == 403
        assert r.json() == {"detail": "No tienes permiso para entrar aquí."}


async def test_seccion_sin_alumnos_responde_200_con_el_resumen_en_cero(
    cuentas: Any, sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    modelo = await sesion_demo.get_one(Seccion, secciones_2026b["ISEE504", "02S"])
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
        r = await _get(cuentas[1], f"/secciones/{vacia.id}/alumnos")
    finally:
        await sesion_demo.execute(delete(Seccion).where(Seccion.id == vacia.id))
        await sesion_demo.commit()
    assert r.status_code == 200
    assert r.json() == {
        "resumen": {
            "alumnos": 0,
            "asistencia_promedio": 0,
            "promedio_parcial": None,
            "clases_registradas": 0,
            "clases_programadas": 0,
        },
        "alumnos": [],
    }


@pytest.mark.parametrize("ruta", ["/docente/secciones", "/secciones/1/alumnos"])
async def test_estudiante_responde_403_y_sin_token_401(cuentas: Any, ruta: str):
    assert (await _get(cuentas[0], ruta)).status_code == 403
    assert (await _get(None, ruta)).status_code == 401


@pytest.mark.parametrize("id_", ["abc", "0", "-1", str(2**63)])
async def test_id_no_numerico_o_fuera_de_rango_responde_422(cuentas: Any, id_: str):
    assert (await _get(cuentas[1], f"/secciones/{id_}/alumnos")).status_code == 422
