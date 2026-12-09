from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app

pytestmark = pytest.mark.anyio


async def _constancia(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/constancia")
    finally:
        app.dependency_overrides.clear()


async def test_alejandra_recibe_su_constancia_en_pdf(
    cuentas: Any, documentos_limpios: None
):
    r = await _constancia(cuentas[0])
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith(
        'inline; filename="Constancia_Matricula_2026B_52-'
    )
    assert r.content.startswith(b"%PDF-")


async def test_en_borrador_responde_404(cuentas: Any, en_borrador: None):
    r = await _constancia(cuentas[0])
    assert r.status_code == 404
    assert r.json() == {
        "detail": "No tienes una matrícula completada en el periodo en curso."
    }


async def test_permisos(cuentas: Any):
    assert (await _constancia(cuentas[1])).status_code == 403
    assert (await _constancia(None)).status_code == 401


async def test_docs_lista_el_endpoint():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    ruta = r.json()["paths"]["/api/v1/estudiante/constancia"]["get"]
    assert "application/pdf" in ruta["responses"]["200"]["content"]
