import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.service import detalles_matriculados
from app.modules.programacion.service import periodo_actual
from app.seed.clerk import personas_demo

pytestmark = pytest.mark.anyio


async def _alejandra_y_periodo(session: AsyncSession) -> tuple[int, int]:
    periodo = await periodo_actual(session)
    assert periodo
    return (await personas_demo(session))["estudiante"].id, periodo.id


async def test_detalles_matriculados_dan_detalle_y_grupo_por_seccion(
    sesion_demo: AsyncSession,
):
    alejandra, periodo = await _alejandra_y_periodo(sesion_demo)
    detalles = await detalles_matriculados(sesion_demo, alejandra, periodo)
    assert len(detalles) == 5
    assert len({d for d, _ in detalles.values()}) == 5
    assert sum(g is not None for _, g in detalles.values()) == 3  # 502, 503 y 505


async def test_un_borrador_o_sin_matricula_no_da_detalles(
    sesion_demo: AsyncSession, en_borrador: None
):
    alejandra, periodo = await _alejandra_y_periodo(sesion_demo)
    assert await detalles_matriculados(sesion_demo, alejandra, periodo) == {}
    assert await detalles_matriculados(sesion_demo, alejandra, 0) == {}
