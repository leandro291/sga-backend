"""Deudas, pagos con Stripe y lo que de ellos se calcula (RF-35)."""

from datetime import datetime
from typing import cast

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, hoy
from app.modules.pagos import schemas
from app.modules.pagos.models import ConceptoPago, Deuda, Pago
from app.modules.programacion import service as programacion

# Pagada = con un pago `succeeded`: se calcula, no se guarda.
_PAGADA = exists().where(Pago.deuda_id == Deuda.id, Pago.estado == "succeeded")


async def tiene_deuda(session: AsyncSession, persona_id: int) -> bool:
    pendiente = exists().where(Deuda.persona_id == persona_id, ~_PAGADA)
    return bool(await session.scalar(select(pendiente)))


async def estado_de_cuenta(
    session: AsyncSession, persona_id: int
) -> schemas.DeudaEstudiante:
    """Sus deudas sin pagar y sus pagos. Solo lee."""
    suyas = Deuda.persona_id == persona_id
    pendientes = (
        await session.execute(
            select(Deuda, ConceptoPago.nombre)
            .join(ConceptoPago, ConceptoPago.id == Deuda.concepto_id)
            .where(suyas, ~_PAGADA)
            .order_by(Deuda.vence_el, Deuda.id)
        )
    ).all()
    pagados = (
        await session.execute(
            select(Pago, ConceptoPago.nombre, Deuda.periodo_id)
            .join(Deuda, Deuda.id == Pago.deuda_id)
            .join(ConceptoPago, ConceptoPago.id == Deuda.concepto_id)
            .where(suyas, Pago.estado == "succeeded")
            .order_by(Pago.pagado_en.desc(), Pago.id.desc())
        )
    ).all()
    ids = {d.periodo_id for d, _ in pendientes} | {i for _, _, i in pagados}
    periodos: dict[int | None, str] = {
        p.id: p.codigo
        for p in await programacion.periodos_por_id(
            session, [i for i in ids if i is not None]
        )
    }
    return schemas.DeudaEstudiante(
        deuda_pendiente=bool(pendientes),
        pendientes=[
            schemas.DeudaPendiente(
                id=d.id,
                concepto=concepto,
                periodo=periodos.get(d.periodo_id),
                emitida_el=d.emitida_el,
                vence_el=d.vence_el,
                dias_para_vencer=(d.vence_el - hoy()).days,
                monto_centimos=d.monto_centimos,
                codigo_pago=d.codigo_pago,
            )
            for d, concepto in pendientes
        ],
        pagos=[
            schemas.PagoHecho(
                # Todo pago `succeeded` (seed y webhook) tiene fecha y recibo.
                fecha=cast(datetime, p.pagado_en).astimezone(LIMA).date(),
                concepto=concepto,
                periodo=periodos.get(periodo_id),
                recibo=cast(str, p.recibo),
                monto_centimos=p.monto_centimos,
            )
            for p, concepto, periodo_id in pagados
        ],
    )
