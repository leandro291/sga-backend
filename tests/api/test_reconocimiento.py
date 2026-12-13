from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app

pytestmark = pytest.mark.anyio

_SIN_RECONOCIMIENTO = {
    "detail": "No figuras entre los tres primeros puestos de ese periodo."
}


async def _reconocimiento(
    claims: dict[str, str] | None, periodo: str = "2026A"
) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1/estudiante/merito/{periodo}/reconocimiento")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("periodo", ["2026A", "2025A"])
async def test_el_podio_recibe_su_reconocimiento_en_pdf(cuentas: Any, periodo: str):
    r = await _reconocimiento(cuentas[0], periodo)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == (
        f'inline; filename="Reconocimiento_{periodo}.pdf"'
    )
    assert r.content.startswith(b"%PDF-")


@pytest.mark.parametrize("periodo", ["2025B", "2024B", "2026B", "2099Z", "2026A%00"])
async def test_sin_podio_responde_el_mismo_404(cuentas: Any, periodo: str):
    r = await _reconocimiento(cuentas[0], periodo)
    assert (r.status_code, r.json()) == (404, _SIN_RECONOCIMIENTO)


async def test_permisos(cuentas: Any):
    assert (await _reconocimiento(cuentas[1])).status_code == 403
    assert (await _reconocimiento(None)).status_code == 401


async def test_aparece_en_docs_y_no_pisa_el_merito():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    rutas = r.json()["paths"]
    ruta = rutas["/api/v1/estudiante/merito/{periodo}/reconocimiento"]["get"]
    assert "application/pdf" in ruta["responses"]["200"]["content"]
    assert "/api/v1/estudiante/merito" in rutas
