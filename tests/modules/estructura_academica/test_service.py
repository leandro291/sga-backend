import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.models import Aula
from app.modules.estructura_academica.service import nombre_sede, nombres_de_aulas
from app.modules.matricula.models import Estudiante
from app.seed.clerk import personas_demo


@pytest.mark.anyio
async def test_nombre_sede(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    estudiante = await sesion_demo.get_one(Estudiante, alejandra.id)
    assert await nombre_sede(sesion_demo, estudiante.sede_id) == "Callao"


@pytest.mark.anyio
async def test_nombres_de_aulas(sesion_demo: AsyncSession):
    aula = await sesion_demo.scalar(select(Aula).where(Aula.nombre == "Aula 302"))
    assert aula is not None
    assert await nombres_de_aulas(sesion_demo, [aula.id]) == {aula.id: "Aula 302"}
    assert await nombres_de_aulas(sesion_demo, []) == {}
