from typing import Any

import httpx
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token, requiere_rol
from app.core.config import settings
from app.main import app
from app.modules.identidad.models import Persona
from app.modules.identidad.schemas import Yo
from app.modules.identidad.service import enlazar_usuario
from app.seed.clerk import organizacion_raiz, personas_demo

pytestmark = pytest.mark.anyio


async def _get_yo(claims: dict[str, Any] | None = None, token: str | None = None):
    """GET /yo; con `claims`, el token se reemplaza por esos claims (sin Clerk)."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    cabeceras = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/yo", headers=cabeceras)
    finally:
        app.dependency_overrides.clear()


async def _enlazar(session: AsyncSession, persona: Persona, sub: str, rol: str):
    await enlazar_usuario(
        session, persona.id, sub, rol, await organizacion_raiz(session)
    )
    await session.commit()


def _prohibido(r: Response) -> bool:
    return r.status_code == 403 and r.json() == {
        "detail": "No tienes permiso para entrar aquí."
    }


async def test_yo_sin_token_responde_401():
    r = await _get_yo()
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


async def test_yo_token_invalido_responde_401(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "clerk_jwt_key", "clave-falsa")
    r = await _get_yo(token="no-es-un-jwt")
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "Bearer"


async def test_yo_token_de_maquina_responde_401_sin_red(
    monkeypatch: pytest.MonkeyPatch,
):
    async def sin_red(*_: Any, **__: Any) -> Response:
        raise AssertionError("no debe haber llamadas a Clerk")

    monkeypatch.setattr(settings, "clerk_jwt_key", "clave-falsa")
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", sin_red)
    r = await _get_yo(token="ak_x")
    assert r.status_code == 401


async def test_yo_sin_external_id_responde_403():
    assert _prohibido(await _get_yo({"sub": "user_a"}))


async def test_yo_external_id_fuera_de_bigint_responde_403():
    assert _prohibido(await _get_yo({"sub": "user_a", "external_id": "9" * 19}))


async def test_yo_cuenta_sin_enlazar_responde_403(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    r = await _get_yo({"sub": "user_a", "external_id": str(alejandra.id)})
    assert _prohibido(r)


async def test_yo_sub_distinto_responde_403(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    await _enlazar(sesion_demo, alejandra, "user_a", "estudiante")
    r = await _get_yo({"sub": "user_otro", "external_id": str(alejandra.id)})
    assert _prohibido(r)


async def test_yo_estudiante_responde_200(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    await _enlazar(sesion_demo, alejandra, "user_a", "estudiante")
    r = await _get_yo({"sub": "user_a", "external_id": str(alejandra.id)})
    assert r.status_code == 200
    assert r.json() == {
        "persona_id": alejandra.id,
        "nombres": "Alejandra",
        "apellido_paterno": "Quispe",
        "apellido_materno": "Huamán",
        "correo": "aquispe@unac.edu.pe",
        "roles": ["estudiante"],
    }


async def test_yo_docente_responde_200(sesion_demo: AsyncSession):
    villanueva = (await personas_demo(sesion_demo))["docente"]
    await _enlazar(sesion_demo, villanueva, "user_d", "docente")
    r = await _get_yo({"sub": "user_d", "external_id": str(villanueva.id)})
    assert r.status_code == 200
    assert r.json()["roles"] == ["docente"]


async def test_yo_rol_sin_fila_de_subtipo_responde_403(sesion_demo: AsyncSession):
    villanueva = (await personas_demo(sesion_demo))["docente"]
    await _enlazar(sesion_demo, villanueva, "user_d", "estudiante")
    r = await _get_yo({"sub": "user_d", "external_id": str(villanueva.id)})
    assert _prohibido(r)


async def test_requiere_rol_con_rol_incorrecto_responde_403():
    alejandra = Yo(
        persona_id=1,
        nombres="Alejandra",
        apellido_paterno="Quispe",
        apellido_materno="Huamán",
        correo="aquispe@unac.edu.pe",
        roles=["estudiante"],
    )
    with pytest.raises(HTTPException) as e:
        await requiere_rol("docente")(alejandra)
    assert e.value.status_code == 403
