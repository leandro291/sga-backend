from datetime import date, time

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.matricula.models import DetalleMatricula, DetalleMatriculaGrupo
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.exceptions import SinPermiso
from app.modules.programacion.models import Grupo, Horario, Periodo, Seccion
from app.modules.programacion.schemas import Bloque
from app.modules.programacion.service import (
    bloques_por_seccion,
    clases_programadas,
    cursos_de_secciones,
    dias_de_secciones,
    fechas_limite,
    periodo_actual,
    periodo_de_ingreso,
    periodo_de_matricula,
    periodos_entre,
    periodos_por_id,
    seccion_del_docente,
    secciones_de,
    secciones_por_id,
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


@pytest.mark.parametrize(
    ("fecha", "codigo"),
    [
        (date(2026, 8, 31), "2026B"),  # primer día
        (date(2026, 12, 19), "2026B"),  # último día
        (date(2026, 12, 20), "2027A"),  # vacaciones: el siguiente
        (date(2030, 1, 1), None),  # después del último
    ],
)
async def test_periodo_de_ingreso(
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    fecha: date,
    codigo: str | None,
):
    monkeypatch.setattr(settings, "fecha_demo", fecha)
    periodo = await periodo_de_ingreso(sesion_demo)
    assert (periodo and periodo.codigo) == codigo


async def test_periodo_de_matricula_con_id_no_exige_futuro(sesion_demo: AsyncSession):
    periodo = await periodo_de_matricula(
        sesion_demo, await _periodo(sesion_demo, "2026B")
    )
    assert periodo is not None  # 2026B ya empezó: sin id no sale
    assert periodo.codigo == "2026B"
    assert periodo.plazo_inicio < date(2026, 12, 3)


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


async def test_clases_programadas_de_la_matricula_de_alejandra(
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
    semana = await clases_programadas(sesion_demo, secciones, grupos)
    assert [(c.dia, c.inicio) for c in semana] == sorted(
        (c.dia, c.inicio) for c in semana
    )
    jueves = await clases_programadas(sesion_demo, secciones, grupos, 4)
    assert len(jueves) == 4
    assert jueves == [c for c in semana if c.dia == 4]
    assert len(semana) > len(jueves)
    assert await clases_programadas(sesion_demo, secciones, grupos, 7) == []


async def test_periodos_por_id_del_mas_nuevo_al_mas_viejo(sesion_demo: AsyncSession):
    viejo = await _periodo(sesion_demo, "2024B")
    nuevo = await _periodo(sesion_demo, "2026B")
    periodos = await periodos_por_id(sesion_demo, [viejo, nuevo])
    assert [p.codigo for p in periodos] == ["2026B", "2024B"]
    assert (periodos[0].inicio, periodos[0].fin) == (
        date(2026, 8, 31),
        date(2026, 12, 19),
    )
    assert await periodos_por_id(sesion_demo, []) == []


async def test_secciones_por_id(sesion_demo: AsyncSession):
    curso = await _isee601(sesion_demo)
    periodo = await _periodo(sesion_demo, "2027A")
    ids = [s.id for s in await secciones_de(sesion_demo, periodo, [curso])]
    secciones = await secciones_por_id(sesion_demo, ids)
    assert sorted((s.codigo, s.curso_id) for s in secciones) == [
        ("01S", curso),
        ("02S", curso),
    ]
    assert all(s.docente_id and s.enlace_clase is None for s in secciones)
    assert await secciones_por_id(sesion_demo, []) == []


async def test_seccion_del_docente_propia_ajena_e_inexistente(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    propia = await seccion_del_docente(
        sesion_demo, villanueva, secciones_2026b["ISEE504", "02S"]
    )
    assert (propia.codigo, propia.docente_id) == ("02S", villanueva)
    assert propia.periodo_id == await _periodo(sesion_demo, "2026B")
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != villanueva).limit(1)
    )
    assert ajena is not None
    for seccion_id in (ajena, 999_999):
        with pytest.raises(SinPermiso):
            await seccion_del_docente(sesion_demo, villanueva, seccion_id)


async def test_dias_y_bloques_de_una_seccion_con_grupo(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    con_grupo = secciones_2026b["ISEE302", "03S"]
    sin_grupo = secciones_2026b["ISEE504", "02S"]
    grupo = await sesion_demo.scalar(
        select(Grupo.id).where(Grupo.seccion_id == con_grupo)
    )
    assert grupo is not None
    # Un horario del grupo en otro día: los días suman el de la sección y el del grupo.
    laboratorio = (
        await sesion_demo.execute(select(Horario).where(Horario.grupo_id == grupo))
    ).scalar_one()
    sesion_demo.add(
        Horario(
            grupo_id=grupo,
            tipo="P",
            dia=2,
            hora_inicio=time(7),
            hora_fin=time(9),
            aula_id=laboratorio.aula_id,
        )
    )
    await sesion_demo.flush()
    try:
        dias = await dias_de_secciones(sesion_demo, [con_grupo, sin_grupo])
        assert dias == {con_grupo: [2, 5], sin_grupo: [4]}
        bloques = await bloques_por_seccion(sesion_demo, con_grupo)
        assert (bloques.seccion, bloques.grupos) == (1, {grupo: 2})
    finally:
        await sesion_demo.rollback()
    bloques = await bloques_por_seccion(sesion_demo, sin_grupo)
    assert (bloques.seccion, bloques.grupos) == (2, {})
    assert await dias_de_secciones(sesion_demo, []) == {}


async def test_fechas_limite_son_las_cuatro_del_seed(sesion_demo: AsyncSession):
    assert await fechas_limite(sesion_demo, await _periodo(sesion_demo, "2026B")) == {
        1: date(2026, 9, 25),
        2: date(2026, 10, 23),
        3: date(2026, 11, 20),
        4: date(2026, 12, 18),
    }
