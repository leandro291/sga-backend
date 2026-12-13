"""Cliente de Cloudinary: documentos privados (`raw`, `authenticated`) y su URL firmada.

El SDK es síncrono: cada llamada de red va en otro hilo. Lanza
`cloudinary.exceptions.Error` si Cloudinary falla.
"""

import asyncio
from typing import IO, Any

import cloudinary
import cloudinary.uploader
import cloudinary.utils

from app.core.config import settings

_PRIVADO = {"resource_type": "raw", "type": "authenticated"}


def _configurar() -> None:
    """Lee las tres `CLOUDINARY_*` en cada uso: así las pruebas pueden cambiarlas."""
    cloud_name = settings.cloudinary_cloud_name
    api_key = settings.cloudinary_api_key
    api_secret = settings.cloudinary_api_secret
    if not (cloud_name and api_key and api_secret):
        raise RuntimeError(
            "Faltan CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY o CLOUDINARY_API_SECRET"
            " en el .env: cópialas de Console › Settings › API Keys."
        )
    cloudinary.config(
        cloud_name=cloud_name, api_key=api_key, api_secret=api_secret, secure=True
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
