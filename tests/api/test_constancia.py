from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app

pytestmark = pytest.mark.anyio


async def _constancia(
    claims: dict[str, str] | None, periodo: str = "2026B"
) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1/matricula/{periodo}/constancia")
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


async def test_alejandra_recibe_la_constancia_de_su_2027a_completada(
    cuentas: Any, completada_2027a_alejandra: int, documentos_limpios: None
):
    r = await _constancia(cuentas[0], "2027A")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == (
        'inline; filename="Constancia_Matricula_2027A_52-1068204.pdf"'
    )
    assert r.content.startswith(b"%PDF-")


_SIN_CONSTANCIA = {"detail": "No tienes una matrícula completada en ese periodo."}


async def test_en_borrador_responde_404(cuentas: Any, en_borrador: None):
    r = await _constancia(cuentas[0])
    assert (r.status_code, r.json()) == (404, _SIN_CONSTANCIA)


async def test_periodo_inexistente_responde_404(cuentas: Any):
    r = await _constancia(cuentas[0], "2099Z")
    assert (r.status_code, r.json()) == (404, _SIN_CONSTANCIA)


async def test_periodo_con_byte_nulo_responde_404(cuentas: Any):
    r = await _constancia(cuentas[0], "2026B%00")
    assert (r.status_code, r.json()) == (404, _SIN_CONSTANCIA)


async def test_permisos(cuentas: Any):
    assert (await _constancia(cuentas[1])).status_code == 403
    assert (await _constancia(None)).status_code == 401


async def test_la_ruta_vieja_ya_no_existe(cuentas: Any):
    app.dependency_overrides[claims_del_token] = lambda: cuentas[0]
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            r = await ac.get("/api/v1/estudiante/constancia")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 404


async def test_docs_lista_solo_el_endpoint_nuevo():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    rutas = r.json()["paths"]
    ruta = rutas["/api/v1/matricula/{periodo}/constancia"]["get"]
    assert "application/pdf" in ruta["responses"]["200"]["content"]
    assert "/api/v1/estudiante/constancia" not in rutas
