from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import obtener_sesion
from app.main import app, lifespan


@pytest.mark.anyio
async def test_salud_con_bd_disponible_responde_200():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/api/v1/salud")
    assert r.status_code == 200
    assert r.json() == {"api": "ok", "base_datos": "ok"}


@pytest.mark.anyio
async def test_salud_con_bd_caida_responde_503():
    class SesionCaida:
        async def execute(self, *_args: object, **_kwargs: object):
            raise OSError("sin conexión")

    async def sesion_caida() -> AsyncIterator[SesionCaida]:
        yield SesionCaida()

    app.dependency_overrides[obtener_sesion] = sesion_caida
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            r = await ac.get("/api/v1/salud")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 503
    assert r.json() == {"api": "ok", "base_datos": "error"}


@pytest.mark.anyio
async def test_la_api_arranca_aunque_la_bd_no_responda(monkeypatch: pytest.MonkeyPatch):
    def sesion_caida() -> None:
        raise OSError("sin conexión")

    monkeypatch.setattr("app.main.session_factory", sesion_caida)
    async with lifespan(app):
        pass  # no lanza: /salud responderá 503
