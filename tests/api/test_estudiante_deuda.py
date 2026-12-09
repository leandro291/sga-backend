from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.main import app
from app.seed import datos

pytestmark = pytest.mark.anyio

FijarDeuda = Callable[[str, bool], Awaitable[None]]


async def _deuda(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/deuda")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("valor", [True, False])
async def test_da_la_deuda_del_estudiante(
    cuentas: Any, fijar_deuda: FijarDeuda, valor: bool
):
    await fijar_deuda(datos.ALEJANDRA, valor)
    r = await _deuda(cuentas[0])
    assert (r.status_code, r.json()) == (200, {"deuda_pendiente": valor})


async def test_docente_recibe_403(cuentas: Any):
    assert (await _deuda(cuentas[1])).status_code == 403


async def test_sin_token_recibe_401():
    assert (await _deuda(None)).status_code == 401
