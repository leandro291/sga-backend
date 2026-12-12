from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app

pytestmark = pytest.mark.anyio


async def _merito(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/merito")
    finally:
        app.dependency_overrides.clear()


async def test_responde_el_orden_de_merito_del_estudiante(cuentas: Any):
    r = await _merito(cuentas[0])
    assert r.status_code == 200
    cuerpo = r.json()
    assert set(cuerpo) == {"promedio_acumulado", "periodos"}
    assert isinstance(cuerpo["promedio_acumulado"], float)
    assert cuerpo["periodos"][0] == {"periodo": "2026B", "ciclo": 5, "merito": None}
    segundo = cuerpo["periodos"][1]
    assert segundo["periodo"] == "2026A"
    assert segundo["merito"] | {"promedio": 0} == {
        "puesto": 2,
        "total": 44,
        "promedio": 0,
        "ciclo": 4,
        "empate": False,
    }


async def test_permisos(cuentas: Any):
    assert (await _merito(cuentas[1])).status_code == 403
    assert (await _merito(None)).status_code == 401


async def test_aparece_en_docs():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    assert "/api/v1/estudiante/merito" in r.json()["paths"]
