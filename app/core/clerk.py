"""Verificación local del token de sesión de Clerk, con la clave pública PEM."""

from typing import Any

from clerk_backend_api.security import VerifyTokenOptions, verify_token_async

from app.core.config import settings


async def verificar_token(token: str) -> dict[str, Any]:
    """Devuelve los claims del token. Lanza `TokenVerificationError` si no es válido."""
    if not settings.clerk_jwt_key:
        raise RuntimeError(
            "Falta CLERK_JWT_KEY en el .env: copia la PEM Public Key del Dashboard de Clerk."
        )
    partes = [p.strip() for p in settings.clerk_authorized_parties.split(",")]
    return await verify_token_async(
        token, VerifyTokenOptions(jwt_key=settings.clerk_jwt_key, authorized_parties=partes)
    )
