from datetime import date

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.actas import cerrar_actas_vencidas
from app.modules.evaluacion.models import Acta, Evaluacion
from app.modules.programacion.models import Periodo, Seccion

pytestmark = pytest.mark.anyio


async def test_cerrar_actas_vencidas_crea_las_que_faltan_una_sola_vez(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    de_2026b = (
        select(Seccion.id)
        .join(Periodo, Periodo.id == Seccion.periodo_id)
        .where(Periodo.codigo == "2026B")
    )
    con_evaluaciones = select(Evaluacion.seccion_id).where(
        Evaluacion.seccion_id.in_(de_2026b)
    )
    try:
        # Con la U4 abierta (3 dic) no hay nada que cerrar.
        assert await cerrar_actas_vencidas(sesion_demo) == 0

        monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
        cerradas = await cerrar_actas_vencidas(sesion_demo)
        esperadas = len(set(await sesion_demo.scalars(con_evaluaciones)))
        assert cerradas == esperadas > 0
        assert await cerrar_actas_vencidas(sesion_demo) == 0
        con_acta = await sesion_demo.scalar(
            select(func.count()).where(Acta.seccion_id.in_(de_2026b))
        )
        assert con_acta == esperadas
        entradas = await sesion_demo.scalar(
            select(func.count()).where(
                Auditoria.tabla == "acta", Auditoria.usuario_id.is_(None)
            )
        )
        assert entradas == esperadas
    finally:
        await sesion_demo.rollback()
        await sesion_demo.execute(delete(Acta).where(Acta.seccion_id.in_(de_2026b)))
        await sesion_demo.execute(delete(Auditoria).where(Auditoria.tabla == "acta"))
        await sesion_demo.commit()
