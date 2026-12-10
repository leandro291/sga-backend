"""Piezas comunes de las pruebas de material: Cloudinary falso y la escena."""

from collections.abc import AsyncIterator
from typing import IO, Any, NamedTuple

import cloudinary.uploader
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.identidad.service import enlazar_usuario
from app.modules.programacion.models import Material, Seccion
from app.seed.clerk import organizacion_raiz, personas_demo

_SUBIDOS = Material.tipo.in_(("silabo", "archivo"))


class CloudinaryFalso:
    """Reemplaza `upload` y `destroy`: anota sus argumentos y no usa la red."""

    RESULTADO = {
        "asset_id": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4",
        "resource_type": "raw",
        "version": 1765000000,
        "bytes": 1234,
    }

    def __init__(self) -> None:
        self.subidas: list[dict[str, Any]] = []
        self.borrados: list[tuple[str, dict[str, Any]]] = []
        self.error: Exception | None = None

    def upload(self, archivo: IO[bytes], **opciones: Any) -> dict[str, Any]:
        if self.error:
            raise self.error
        self.subidas.append(opciones)
        return {**self.RESULTADO, "public_id": opciones["public_id"]}

    def destroy(self, public_id: str, **opciones: Any) -> dict[str, str]:
        self.borrados.append((public_id, opciones))
        return {"result": "ok"}


@pytest.fixture
def falso(monkeypatch: pytest.MonkeyPatch) -> CloudinaryFalso:
    falso = CloudinaryFalso()
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")
    monkeypatch.setattr(cloudinary.uploader, "upload", falso.upload)
    monkeypatch.setattr(cloudinary.uploader, "destroy", falso.destroy)
    return falso


class Escena(NamedTuple):
    suya: int
    ajena: int
    docente: dict[str, str]
    estudiante: dict[str, str]


@pytest.fixture
async def escena(sesion_demo: AsyncSession) -> AsyncIterator[Escena]:
    """Villanueva (docente) y Alejandra enlazados; una sección suya y una ajena."""
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    villanueva, alejandra = personas["docente"], personas["estudiante"]
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await sesion_demo.execute(delete(Material).where(_SUBIDOS))
    await sesion_demo.commit()
    ultimo = await sesion_demo.scalar(select(func.coalesce(func.max(Material.id), 0)))
    primera = select(func.min(Seccion.id))
    suya = await sesion_demo.scalar(primera.where(Seccion.docente_id == villanueva.id))
    ajena = await sesion_demo.scalar(primera.where(Seccion.docente_id != villanueva.id))
    assert suya and ajena
    yield Escena(
        suya,
        ajena,
        {"sub": "user_d", "external_id": str(villanueva.id)},
        {"sub": "user_a", "external_id": str(alejandra.id)},
    )
    await sesion_demo.execute(delete(Material).where(Material.id > (ultimo or 0)))
    await sesion_demo.commit()
