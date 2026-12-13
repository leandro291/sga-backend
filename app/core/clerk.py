"""Verificación local del token de sesión de Clerk, con la clave pública PEM."""

from typing import Any

from clerk_backend_api.security import VerifyTokenOptions, verify_token_async
from clerk_backend_api.security.machine import get_token_type
from clerk_backend_api.security.types import (
    TokenType,
    TokenVerificationError,
    TokenVerificationErrorReason,
)

from app.core.config import settings


async def verificar_token(token: str) -> dict[str, Any]:
    """Devuelve los claims del token. Lanza `TokenVerificationError` si no es válido."""
    if not settings.clerk_jwt_key:
        raise RuntimeError(
            "Falta CLERK_JWT_KEY en el .env: copia la PEM Public Key del Dashboard."
        )
    # Solo tokens de sesión: los «de máquina» harían que el SDK llame a Clerk.
    if get_token_type(token) is not TokenType.SESSION_TOKEN:
        raise TokenVerificationError(TokenVerificationErrorReason.INVALID_TOKEN_TYPE)
    partes = [p.strip() for p in settings.clerk_authorized_parties.split(",")]
    return await verify_token_async(
        token,
        VerifyTokenOptions(jwt_key=settings.clerk_jwt_key, authorized_parties=partes),
    )
