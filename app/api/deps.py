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


def prohibido() -> HTTPException:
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


def rol_del_token(claims: dict[str, Any]) -> str | None:
    """El claim `rol` (la metadata pública de Clerk) si es `estudiante` o `docente`;
    nulo, lista, texto sin resolver u otro valor cuentan como sin rol."""
    rol = claims.get("rol")
    return rol if isinstance(rol, str) and rol in _TIENE_SU_FILA else None


async def con_roles_validos(session: AsyncSession, yo: Yo, rol: str | None) -> Yo:
    """`yo` con solo los roles que cumplen la regla 9. Si hay `rol` (el del token),
    debe ser el único que tiene en la base: otro, o ambos, dan 403."""
    yo.roles = [
        r
        for r in yo.roles
        if r in _TIENE_SU_FILA and await _TIENE_SU_FILA[r](session, yo.persona_id)
    ]
    if rol is not None and yo.roles != [rol]:
        raise prohibido()
    return yo


async def identificar(session: AsyncSession, claims: dict[str, Any]) -> Yo | None:
    """La persona del token con solo los roles que cumplen la regla 9, o 403.

    Con `external_id` numérico: la cuenta que ya existía (si el token trae `rol`, debe
    ser el de la base). Sin `external_id` (nulo o vacío): la cuenta se busca por `sub`
    y el token debe traer un `rol` igual al de la base. Solo en este segundo camino
    devuelve `None` (no hay cuenta aún): quien llama decide si la crea.
    """
    sub, external_id = claims.get("sub"), claims.get("external_id")
    if not (isinstance(sub, str) and sub):
        raise prohibido()
    rol = rol_del_token(claims)
    if external_id is None or external_id == "":
        if rol is None:
            raise prohibido()
        yo = await identidad.buscar_por_sub(session, sub)
        if yo is None:
            return None
    else:
        if not (
            isinstance(external_id, str)
            and external_id.isascii()
            and external_id.isdigit()
            and len(external_id) <= 18  # cabe en BIGINT
        ):
            raise prohibido()
        yo = await identidad.buscar_usuario(session, int(external_id), sub)
        if yo is None:
            raise prohibido()
    return await con_roles_validos(session, yo, rol)


async def usuario_actual(
    session: SesionBD, claims: Annotated[dict[str, Any], Depends(claims_del_token)]
) -> Yo:
    """La persona del token; nunca escribe: solo `GET /yo` crea cuentas."""
    yo = await identificar(session, claims)
    if yo is None:
        raise prohibido()
    return yo


UsuarioActual = Annotated[Yo, Depends(usuario_actual)]


def requiere_rol(*roles: str) -> Callable[[Yo], Awaitable[Yo]]:
    """Dependencia que deja pasar solo a quien tiene alguno de los roles."""

    async def dependencia(usuario: UsuarioActual) -> Yo:
        if not set(roles) & set(usuario.roles):
            raise prohibido()
        return usuario

    return dependencia
