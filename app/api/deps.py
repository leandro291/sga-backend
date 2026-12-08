from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated, Any

from clerk_backend_api.security import TokenVerificationError
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clerk import verificar_token
from app.core.db import session_factory
from app.modules.identidad import service as identidad
from app.modules.identidad.schemas import Yo
from app.modules.matricula import service as matricula


async def obtener_sesion() -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


SesionBD = Annotated[AsyncSession, Depends(obtener_sesion)]

_bearer = HTTPBearer(auto_error=False)

# Regla 9: el rol solo vale si existe su fila de subtipo.
_TIENE_SU_FILA: dict[str, Callable[[AsyncSession, int], Awaitable[bool]]] = {
    "estudiante": matricula.es_estudiante,
    "docente": identidad.es_docente,
}


def _no_autenticado() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Inicia sesión para continuar.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _prohibido() -> HTTPException:
    return HTTPException(
        status.HTTP_403_FORBIDDEN, "No tienes permiso para entrar aquí."
    )


async def claims_del_token(
    credenciales: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> dict[str, Any]:
    if credenciales is None:
        raise _no_autenticado()
    try:
        return await verificar_token(credenciales.credentials)
    except TokenVerificationError as e:
        raise _no_autenticado() from e


async def usuario_actual(
    session: SesionBD, claims: Annotated[dict[str, Any], Depends(claims_del_token)]
) -> Yo:
    """La persona del token, con solo los roles que cumplen la regla 9."""
    external_id, sub = claims.get("external_id"), claims.get("sub")
    if not (
        isinstance(external_id, str)
        and external_id.isascii()
        and external_id.isdigit()
        and len(external_id) <= 18  # cabe en BIGINT
        and isinstance(sub, str)
    ):
        raise _prohibido()
    yo = await identidad.buscar_usuario(session, int(external_id), sub)
    if yo is None:
        raise _prohibido()
    yo.roles = [
        r
        for r in yo.roles
        if r in _TIENE_SU_FILA and await _TIENE_SU_FILA[r](session, yo.persona_id)
    ]
    return yo


UsuarioActual = Annotated[Yo, Depends(usuario_actual)]


def requiere_rol(*roles: str) -> Callable[[Yo], Awaitable[Yo]]:
    """Dependencia que deja pasar solo a quien tiene alguno de los roles."""

    async def dependencia(usuario: UsuarioActual) -> Yo:
        if not set(roles) & set(usuario.roles):
            raise _prohibido()
        return usuario

    return dependencia
