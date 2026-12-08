"""Cliente de Cloudinary: documentos privados (`raw`, `authenticated`) y su URL firmada.

El SDK es síncrono: cada llamada de red va en otro hilo. Lanza
`cloudinary.exceptions.Error` si Cloudinary falla.
"""

import asyncio
from typing import IO, Any
from urllib.parse import urlsplit

import cloudinary
import cloudinary.uploader
import cloudinary.utils

from app.core.config import settings

_PRIVADO = {"resource_type": "raw", "type": "authenticated"}


def _configurar() -> None:
    """Lee `CLOUDINARY_URL` en cada uso: así las pruebas pueden cambiarla."""
    url = urlsplit(settings.cloudinary_url or "")
    if not (url.scheme == "cloudinary" and url.username and url.password):
        raise RuntimeError(
            "Falta CLOUDINARY_URL en el .env: cópiala de Console › Settings › API Keys."
        )
    cloudinary.config(
        cloud_name=url.hostname,
        api_key=url.username,
        api_secret=url.password,
        secure=True,
    )


async def subir(archivo: IO[bytes], public_id: str) -> dict[str, Any]:
    """Sube el archivo; devuelve el resultado de Cloudinary (`asset_id`…)."""
    _configurar()
    return await asyncio.to_thread(
        cloudinary.uploader.upload, archivo, public_id=public_id, **_PRIVADO
    )


async def borrar(public_id: str) -> None:
    _configurar()
    await asyncio.to_thread(cloudinary.uploader.destroy, public_id, **_PRIVADO)


def url_firmada(public_id: str) -> str:
    """URL firmada, sin vencimiento: solo se entrega a quien tiene permiso."""
    _configurar()
    url, _ = cloudinary.utils.cloudinary_url(
        public_id, sign_url=True, secure=True, **_PRIVADO
    )
    return url
