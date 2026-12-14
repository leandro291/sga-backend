from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app
from app.seed import datos

pytestmark = pytest.mark.anyio


async def _calificaciones(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/calificaciones")
    finally:
        app.dependency_overrides.clear()


async def test_calificaciones_responde_con_la_forma_del_contrato(cuentas: Any):
    r = await _calificaciones(cuentas[0])
    assert r.status_code == 200
    periodos = r.json()["periodos"]
    assert [(p["periodo"], p["estado"]) for p in periodos][:2] == [
        ("2026B", "en_curso"),
        ("2026A", "finalizado"),
    ]
    curso = next(c for c in periodos[0]["cursos"] if c["codigo"] == "ISEE504")
    assert set(curso) == {
        "codigo",
        "nombre",
        "seccion",
        "docente",
        "unidades",
        "evaluaciones",
        "promedio",
    }
    assert curso["seccion"] == "02S"
    assert curso["promedio"] == 8  # (13 + 8 + 12) / 4 = 8,25: la U4 aún no cuenta
    assert curso["unidades"][0] == {
        "numero": 1,
        "nota": 13.0,
        "vencida": True,
        "limite": "2026-09-25",
    }
    assert curso["unidades"][3] == {
        "numero": 4,
        "nota": None,
        "vencida": False,
        "limite": "2026-12-18",
    }
    assert curso["evaluaciones"][0] == {
        "codigo": "P1U1",
        "nombre": "Práctica calificada 1 · Unidad 1",
        "unidad": 1,
        "peso": 25,
        "nota": 13.0,
    }


async def test_lo_que_guarda_el_docente_lo_ve_el_alumno(cuentas: Any, seccion: int):
    app.dependency_overrides[claims_del_token] = lambda: cuentas[1]
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            ruta = f"/api/v1/secciones/{seccion}/notas"
            alumnos = (await ac.get(ruta)).json()["alumnos"]
            detalle = next(
                a["detalle_id"] for a in alumnos if a["codigo"] == datos.ALEJANDRA
            )
            celda = {"detalle_id": detalle, "codigo": "P1U4", "nota": 17}
            assert (await ac.put(ruta, json={"notas": [celda]})).status_code == 200
    finally:
        app.dependency_overrides.clear()

    periodo = (await _calificaciones(cuentas[0])).json()["periodos"][0]
    curso = next(c for c in periodo["cursos"] if c["codigo"] == "ISEE504")
    assert curso["unidades"][3]["nota"] == 17
    assert curso["evaluaciones"][3]["nota"] == 17
    assert curso["promedio"] == 13  # (13 + 8 + 12 + 17) / 4 = 12,5


async def test_calificaciones_permisos(cuentas: Any):
    assert (await _calificaciones(cuentas[1])).status_code == 403
    assert (await _calificaciones(None)).status_code == 401


async def test_calificaciones_aparece_en_docs():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    assert "/api/v1/estudiante/calificaciones" in r.json()["paths"]
