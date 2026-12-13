"""Deudas, pagos con Stripe y lo que de ellos se calcula (RF-35)."""

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.pagos.models import Deuda, Pago

# Pagada = con un pago `succeeded`: se calcula, no se guarda.
_PAGADA = exists().where(Pago.deuda_id == Deuda.id, Pago.estado == "succeeded")


async def tiene_deuda(session: AsyncSession, persona_id: int) -> bool:
    pendiente = exists().where(Deuda.persona_id == persona_id, ~_PAGADA)
    return bool(await session.scalar(select(pendiente)))
