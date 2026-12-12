import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante
from app.modules.matricula.service import ficha_del_estudiante
from app.modules.planes_estudio.service import nombre_plan
from app.seed import datos

pytestmark = pytest.mark.anyio


async def test_ficha_de_alejandra(sesion_demo: AsyncSession):
    persona = await sesion_demo.scalar(
        select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
    )
    assert persona is not None
    ficha = await ficha_del_estudiante(sesion_demo, persona)
    assert (ficha.codigo, ficha.ingreso, ficha.sede) == (
        datos.ALEJANDRA,
        "2024B",
        "Callao",
    )
    assert await nombre_plan(sesion_demo, ficha.plan_id) == "Plan de estudios 2023"
