import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.service import nombre_sede
from app.modules.matricula.models import Estudiante
from app.seed.clerk import personas_demo


@pytest.mark.anyio
async def test_nombre_sede(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    estudiante = await sesion_demo.get_one(Estudiante, alejandra.id)
    assert await nombre_sede(sesion_demo, estudiante.sede_id) == "Callao"
