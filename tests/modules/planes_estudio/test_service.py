import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante
from app.modules.planes_estudio.service import cursos_del_plan, nombre_plan
from app.seed.clerk import personas_demo

pytestmark = pytest.mark.anyio


async def _plan_de_alejandra(session: AsyncSession) -> int:
    alejandra = (await personas_demo(session))["estudiante"]
    return (await session.get_one(Estudiante, alejandra.id)).plan_id


async def test_cursos_del_plan_por_ciclo_con_prerrequisitos(sesion_demo: AsyncSession):
    cursos = await cursos_del_plan(sesion_demo, await _plan_de_alejandra(sesion_demo))
    assert [(c.ciclo, c.codigo) for c in cursos] == sorted(
        (c.ciclo, c.codigo) for c in cursos
    )
    isee601 = next(c for c in cursos if c.codigo == "ISEE601")
    assert [r.codigo for r in isee601.requisitos] == ["ISEE503"]
    assert next(c for c in cursos if c.codigo == "ISEG101").requisitos == []


async def test_nombre_plan(sesion_demo: AsyncSession):
    plan = await _plan_de_alejandra(sesion_demo)
    assert await nombre_plan(sesion_demo, plan) == "Plan de estudios 2023"
