import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante
from app.modules.planes_estudio.models import PlanEstudios, Prerrequisito
from app.modules.planes_estudio.service import (
    creditos_de_cursos,
    cursos_del_plan,
    equivalencias_de,
    nombre_plan,
    nombres_de_cursos,
    planes_de_la_carrera,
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


async def test_planes_de_la_carrera_marca_el_propio(sesion_demo: AsyncSession):
    planes = await planes_de_la_carrera(
        sesion_demo, await _plan_de_alejandra(sesion_demo)
    )
    assert [(p.nombre[-4:], p.cursos, p.propio) for p in planes] == [
        ("2019", 66, False),
        ("2023", 66, True),
        ("2026", 64, False),
    ]


async def test_equivalencias_del_plan_2023_y_plan_sin_ellas(sesion_demo: AsyncSession):
    plan = await _plan_de_alejandra(sesion_demo)
    filas = {e.curso_id: e for e in await equivalencias_de(sesion_demo, plan)}
    cursos = {c.codigo: c.id for c in await cursos_del_plan(sesion_demo, plan)}
    assert len(filas) == 65
    assert cursos["ISEG206"] not in filas  # el seed no le da equivalente
    for codigo in ("ISEE404", "ISEE504"):
        e = filas[cursos[codigo]]
        assert (e.codigo, e.tipo, e.plan) == (
            "EL-301",
            "contenido",
            "Plan de estudios 2026",
        )
    plan_2026 = (await planes_de_la_carrera(sesion_demo, plan))[-1]
    assert plan_2026.nombre == "Plan de estudios 2026"
    ultimo = await sesion_demo.scalar(
        select(PlanEstudios.id).where(PlanEstudios.nombre == plan_2026.nombre)
    )
    assert ultimo and await equivalencias_de(sesion_demo, ultimo) == []
