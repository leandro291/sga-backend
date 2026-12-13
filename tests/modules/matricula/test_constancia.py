import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.models import Docente
from app.modules.matricula.exceptions import SinMatriculaCompletada
from app.modules.matricula.models import Estudiante
from app.modules.matricula.service import datos_constancia
from app.seed import datos

pytestmark = pytest.mark.anyio


async def _alejandra(session: AsyncSession) -> int:
    return (
        await session.execute(
            select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
        )
    ).scalar_one()


async def test_alejandra_tiene_5_cursos_con_su_total_y_horario_ordenado(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    c = await datos_constancia(sesion_demo, await _alejandra(sesion_demo), "2026B")
    assert (c.matricula_id, c.numero, c.periodo, c.codigo_estudiante) == (
        matricula_2026b_alejandra,
        datos.NUMEROS_ALEJANDRA["2026B"],
        "2026B",
        datos.ALEJANDRA,
    )
    assert len(c.cursos) == 5
    assert c.total_creditos == sum(k.creditos for k in c.cursos)
    for k in c.cursos:
        assert k.bloques
        assert k.bloques == sorted(k.bloques, key=lambda b: (b.dia, b.inicio))
    # Base de Datos III: teoría en la sección y laboratorio en su grupo 90G
    bd3 = next(k for k in c.cursos if k.nombre == "Base de Datos III")
    assert (bd3.grupo, [b.tipo for b in bd3.bloques].count("L")) == ("90G", 1)


async def test_borrador_no_da_constancia(sesion_demo: AsyncSession, en_borrador: None):
    with pytest.raises(SinMatriculaCompletada):
        await datos_constancia(sesion_demo, await _alejandra(sesion_demo), "2026B")


async def test_alejandra_2027a_completada_da_sus_cursos_con_el_total(
    sesion_demo: AsyncSession, completada_2027a_alejandra: int
):
    c = await datos_constancia(sesion_demo, await _alejandra(sesion_demo), "2027A")
    assert (c.matricula_id, c.numero, c.periodo) == (
        completada_2027a_alejandra,
        datos.NUMEROS_ALEJANDRA["2027A"],
        "2027A",
    )
    assert len(c.cursos) == len(datos.MATRICULA_2027A_ALEJANDRA)
    assert c.total_creditos == sum(k.creditos for k in c.cursos)


async def test_2027a_en_borrador_no_da_constancia(sesion_demo: AsyncSession):
    with pytest.raises(SinMatriculaCompletada):
        await datos_constancia(sesion_demo, await _alejandra(sesion_demo), "2027A")


async def test_periodo_inexistente_no_da_constancia(sesion_demo: AsyncSession):
    with pytest.raises(SinMatriculaCompletada):
        await datos_constancia(sesion_demo, await _alejandra(sesion_demo), "2099Z")


async def test_sin_matricula_no_da_constancia(sesion_demo: AsyncSession):
    docente = await sesion_demo.scalar(select(Docente.persona_id).limit(1))
    assert docente is not None  # un docente no tiene matrícula
    with pytest.raises(SinMatriculaCompletada):
        await datos_constancia(sesion_demo, docente, "2026B")
