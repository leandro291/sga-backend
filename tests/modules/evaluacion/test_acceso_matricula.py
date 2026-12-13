from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.evaluacion.avance import acceso_a_matricula
from app.modules.matricula.models import Estudiante
from app.modules.matricula.service import Congelada
from app.modules.planes_estudio.service import cursos_del_plan
from app.modules.programacion.models import Periodo
from app.seed import datos

pytestmark = pytest.mark.anyio


async def _acceso(session: AsyncSession) -> tuple[Congelada | None, set[str]]:
    """El acceso de Alejandra y los códigos de sus cursos aprobados."""
    alejandra = (
        await session.execute(
            select(Estudiante).where(Estudiante.codigo == datos.ALEJANDRA)
        )
    ).scalar_one()
    acceso = await acceso_a_matricula(session, alejandra.persona_id)
    codigos = {
        c.codigo
        for c in await cursos_del_plan(session, alejandra.plan_id)
        if c.id in acceso.aprobados
    }
    return acceso.congelada, codigos


async def test_en_curso_congela_hasta_el_dia_despues_de_la_u4(
    sesion_demo: AsyncSession,
):
    congelada, aprobados = await _acceso(sesion_demo)  # hoy = 2026-12-03

    id_2026b = await sesion_demo.scalar(
        select(Periodo.id).where(Periodo.codigo == "2026B")
    )
    assert congelada is not None
    assert (congelada.periodo_id, congelada.desde) == (id_2026b, date(2026, 12, 19))
    # Un curso en curso no aprueba: no habilita a su dependiente (ISEE601 pide ISEE503).
    assert {"ISEE405", "ISEE407"} <= aprobados
    assert not {"ISEE503", "ISEE505"} & aprobados


async def test_publicado_aprueba_con_11_y_no_con_menos(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))

    congelada, aprobados = await _acceso(sesion_demo)

    assert congelada is None
    assert {"ISEE503", "ISEE505"} <= aprobados  # notas 13 y 11
    assert not {"ISEE501", "ISEE502", "ISEE504"} & aprobados  # notas 10, 8 y 8
