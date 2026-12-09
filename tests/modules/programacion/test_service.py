from datetime import date, time

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import DetalleMatricula, DetalleMatriculaGrupo
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.models import Periodo, Seccion
from app.modules.programacion.schemas import Bloque
from app.modules.programacion.service import (
    clases_del_dia,
    cursos_de_secciones,
    periodo_actual,
    periodo_de_matricula,
    periodos_entre,
    secciones_de,
)

pytestmark = pytest.mark.anyio


async def _periodo(session: AsyncSession, codigo: str) -> int:
    return (
        await session.execute(select(Periodo.id).where(Periodo.codigo == codigo))
    ).scalar_one()


async def _isee601(session: AsyncSession) -> int:
    """El ISEE601 del plan con secciones en 2027A (el 2023)."""
    return (
        await session.execute(
            select(Curso.id)
            .join(Seccion, Seccion.curso_id == Curso.id)
            .where(Curso.codigo == "ISEE601")
            .distinct()
        )
    ).scalar_one()


async def test_periodo_de_matricula_es_el_siguiente(sesion_demo: AsyncSession):
    periodo = await periodo_de_matricula(sesion_demo)  # hoy = 2026-12-03
    assert periodo is not None
    assert (
        periodo.codigo,
        periodo.max_creditos,
        periodo.plazo_inicio,
        periodo.plazo_fin,
    ) == ("2027A", 22, date(2027, 3, 15), date(2027, 3, 26))


async def test_periodo_de_matricula_sin_evento_es_none(sesion_demo: AsyncSession):
    # Un periodo antes de 2027A y sin plazo: el siguiente no se salta.
    intermedio = Periodo(
        codigo="2099A",
        inicio=date(2027, 1, 10),
        fin=date(2027, 2, 10),
        max_creditos=22,
    )
    sesion_demo.add(intermedio)
    await sesion_demo.commit()
    try:
        assert await periodo_de_matricula(sesion_demo) is None
    finally:
        await sesion_demo.delete(intermedio)
        await sesion_demo.commit()


async def test_periodos_entre(sesion_demo: AsyncSession):
    desde = await _periodo(sesion_demo, "2024B")
    hasta = await _periodo(sesion_demo, "2027A")
    assert await periodos_entre(sesion_demo, desde, hasta) == 5
    assert await periodos_entre(sesion_demo, hasta, hasta) == 0


async def test_secciones_de_separa_los_bloques_de_cada_grupo(sesion_demo: AsyncSession):
    curso = await _isee601(sesion_demo)
    periodo = await _periodo(sesion_demo, "2027A")
    s01, s02 = await secciones_de(sesion_demo, periodo, [curso])
    assert (s01.codigo, s02.codigo) == ("01S", "02S")
    # La teoría es de la sección; el laboratorio, de cada grupo.
    assert s01.bloques == [Bloque(tipo="T", dia=1, inicio=time(8, 0), fin=time(9, 40))]
    assert [(g.codigo, g.bloques) for g in s01.grupos] == [
        ("90G", [Bloque(tipo="L", dia=3, inicio=time(13, 50), fin=time(17, 10))]),
        ("91G", [Bloque(tipo="L", dia=4, inicio=time(13, 50), fin=time(17, 10))]),
    ]


async def test_cursos_de_secciones(sesion_demo: AsyncSession):
    curso = await _isee601(sesion_demo)
    periodo = await _periodo(sesion_demo, "2027A")
    ids = [s.id for s in await secciones_de(sesion_demo, periodo, [curso])]
    assert await cursos_de_secciones(sesion_demo, ids) == {curso}


async def test_periodo_actual_contiene_a_hoy_o_es_none(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    actual = await periodo_actual(sesion_demo)  # hoy = 2026-12-03
    assert actual is not None
    assert actual.codigo == "2026B"
    monkeypatch.setattr(
        "app.modules.programacion.service.hoy", lambda: date(2027, 1, 10)
    )
    assert await periodo_actual(sesion_demo) is None


async def test_clases_del_dia_de_la_matricula_de_alejandra(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    secciones = list(
        await sesion_demo.scalars(
            select(DetalleMatricula.seccion_id).where(
                DetalleMatricula.matricula_id == matricula_2026b_alejandra
            )
        )
    )
    grupos = list(
        await sesion_demo.scalars(
            select(DetalleMatriculaGrupo.grupo_id)
            .join(
                DetalleMatricula,
                DetalleMatricula.id == DetalleMatriculaGrupo.detalle_id,
            )
            .where(DetalleMatricula.matricula_id == matricula_2026b_alejandra)
        )
    )
    jueves = await clases_del_dia(sesion_demo, secciones, grupos, 4)
    assert len(jueves) == 4
    assert [c.inicio for c in jueves] == sorted(c.inicio for c in jueves)
    assert await clases_del_dia(sesion_demo, secciones, grupos, 7) == []
