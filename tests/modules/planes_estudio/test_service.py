import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante
from app.modules.planes_estudio.models import Prerrequisito
from app.modules.planes_estudio.service import (
    creditos_de_cursos,
    cursos_del_plan,
    nombre_plan,
    nombres_de_cursos,
)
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


async def test_cursos_del_plan_separa_los_correquisitos(sesion_demo: AsyncSession):
    plan = await _plan_de_alejandra(sesion_demo)
    ids = {c.codigo: c.id for c in await cursos_del_plan(sesion_demo, plan)}
    relacion = Prerrequisito(
        curso_id=ids["ISEE604"], requisito_id=ids["ISEE605"], tipo="correquisito"
    )
    sesion_demo.add(relacion)
    await sesion_demo.commit()
    try:
        cursos = {c.codigo: c for c in await cursos_del_plan(sesion_demo, plan)}
    finally:
        await sesion_demo.delete(relacion)
        await sesion_demo.commit()

    assert [r.codigo for r in cursos["ISEE604"].correquisitos] == ["ISEE605"]
    assert "ISEE605" not in [r.codigo for r in cursos["ISEE604"].requisitos]
    assert [r.codigo for r in cursos["ISEE601"].requisitos] == ["ISEE503"]
    assert cursos["ISEE601"].correquisitos == []


async def test_nombre_plan(sesion_demo: AsyncSession):
    plan = await _plan_de_alejandra(sesion_demo)
    assert await nombre_plan(sesion_demo, plan) == "Plan de estudios 2023"


async def test_nombres_de_cursos(sesion_demo: AsyncSession):
    cursos = await cursos_del_plan(sesion_demo, await _plan_de_alejandra(sesion_demo))
    isee504 = next(c for c in cursos if c.codigo == "ISEE504")
    assert await nombres_de_cursos(sesion_demo, [isee504.id]) == {
        isee504.id: "Sistemas Digitales"
    }
    assert await nombres_de_cursos(sesion_demo, []) == {}


async def test_creditos_de_cursos(sesion_demo: AsyncSession):
    cursos = await cursos_del_plan(sesion_demo, await _plan_de_alejandra(sesion_demo))
    isee504 = next(c for c in cursos if c.codigo == "ISEE504")
    assert await creditos_de_cursos(sesion_demo, [isee504.id]) == {
        isee504.id: isee504.creditos
    }
    assert await creditos_de_cursos(sesion_demo, []) == {}
