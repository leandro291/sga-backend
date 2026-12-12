from decimal import ROUND_HALF_UP, Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.evaluacion.merito import merito_de, orden_de_merito, puestos
from app.modules.matricula.models import DetalleMatricula, Estudiante, Matricula
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.models import Periodo, Seccion
from app.seed import datos

pytestmark = pytest.mark.anyio


def test_puestos_con_empate_salta_el_siguiente():
    p = puestos({1: Decimal("15.00"), 2: Decimal("15.00"), 3: Decimal("14.99")})
    assert p == {1: (1, True), 2: (1, True), 3: (3, False)}
    assert puestos({}) == {}


async def _alejandra(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
        )
        or 0
    )


async def _periodo(session: AsyncSession, codigo: str) -> int:
    return await session.scalar(select(Periodo.id).where(Periodo.codigo == codigo)) or 0


async def _cursos_de_alejandra(
    session: AsyncSession, codigos: list[str]
) -> list[tuple[int, int]]:
    """(créditos, nota final) de sus cursos en esos periodos, leídos a mano."""
    filas = await session.execute(
        select(Curso.creditos, Curso.codigo)
        .join(Seccion, Seccion.curso_id == Curso.id)
        .join(DetalleMatricula, DetalleMatricula.seccion_id == Seccion.id)
        .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
        .join(Periodo, Periodo.id == Matricula.periodo_id)
        .where(
            Matricula.estudiante_id == await _alejandra(session),
            Periodo.codigo.in_(codigos),
        )
    )
    return [(c, datos.NOTAS_FINALES_ALEJANDRA[codigo]) for c, codigo in filas]


def _a_mano(cursos: list[tuple[int, int]]) -> float:
    suma = Decimal(sum(c * n for c, n in cursos)) / sum(c for c, _ in cursos)
    return float(suma.quantize(Decimal("0.01"), ROUND_HALF_UP))


@pytest.mark.parametrize(("codigo", "ciclo"), [("2026A", 4), ("2025A", 2)])
async def test_merito_de_da_puesto_total_y_promedio_a_mano(
    sesion_demo: AsyncSession, codigo: str, ciclo: int
):
    merito = await merito_de(
        sesion_demo, await _alejandra(sesion_demo), await _periodo(sesion_demo, codigo)
    )
    assert merito is not None
    assert (merito.puesto, merito.total, merito.ciclo, merito.empate) == (
        datos.PUESTOS_ALEJANDRA[codigo],
        44,
        ciclo,
        False,
    )
    assert merito.promedio == _a_mano(await _cursos_de_alejandra(sesion_demo, [codigo]))


async def test_merito_de_es_none_sin_publicar_o_sin_matricula(
    sesion_demo: AsyncSession,
):
    alejandra = await _alejandra(sesion_demo)
    # 2026B (su U4 vence en diciembre) y 2027A (borrador) no se publican.
    for codigo in ("2026B", "2027A"):
        assert (
            await merito_de(sesion_demo, alejandra, await _periodo(sesion_demo, codigo))
            is None
        )


async def test_orden_de_merito_lista_los_periodos_y_acumula_los_publicados(
    sesion_demo: AsyncSession,
):
    orden = await orden_de_merito(sesion_demo, await _alejandra(sesion_demo))
    assert [(p.periodo, p.ciclo) for p in orden.periodos] == [
        ("2026B", 5),
        ("2026A", 4),
        ("2025B", 3),
        ("2025A", 2),
        ("2024B", 1),
    ]
    assert [p.merito.puesto if p.merito else None for p in orden.periodos] == [
        None,
        2,
        19,
        3,
        15,
    ]
    publicados = ["2026A", "2025B", "2025A", "2024B"]
    assert orden.promedio_acumulado == _a_mano(
        await _cursos_de_alejandra(sesion_demo, publicados)
    )
