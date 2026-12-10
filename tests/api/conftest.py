"""La escena de las pruebas de material: el docente, el estudiante y dos secciones."""

from collections.abc import AsyncIterator
from typing import NamedTuple

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.service import enlazar_usuario
from app.modules.programacion.models import Material, Seccion
from app.seed.clerk import organizacion_raiz, personas_demo

_SUBIDOS = Material.tipo.in_(("silabo", "archivo"))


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
