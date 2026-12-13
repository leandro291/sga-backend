"""Deudas, pagos con Stripe y lo que de ellos se calcula (RF-35)."""

from datetime import datetime
from typing import cast

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import pasarela
from app.core.fecha import LIMA, hoy
from app.modules.identidad import service as identidad
from app.modules.pagos import schemas
from app.modules.pagos.exceptions import (
    DeudaNoEncontrada,
    DeudaPagada,
    PagoEnConfirmacion,
    PagosNoConfigurados,
)
from app.modules.pagos.models import ConceptoPago, Deuda, Pago
from app.modules.programacion import service as programacion

# Pagada = con un pago `succeeded`: se calcula, no se guarda.
_PAGADA = exists().where(Pago.deuda_id == Deuda.id, Pago.estado == "succeeded")


async def _esta_pagada(session: AsyncSession, deuda_id: int) -> bool:
    pagada = select(_PAGADA).where(Deuda.id == deuda_id)
    return bool(await session.scalar(pagada))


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


async def iniciar_pago(session: AsyncSession, persona_id: int, deuda_id: int) -> str:
    """La URL de la página de Stripe para pagar esa deuda suya: reutiliza la que sigue
    abierta. El monto, la moneda y el concepto salen de la base."""
    if not pasarela.disponible():
        raise PagosNoConfigurados
    # Bloquea la deuda: dos pedidos a la vez no abren dos páginas.
    # ponytail: la fila queda bloqueada durante las llamadas a Stripe; con una deuda por
    # persona no estorba a nadie más.
    fila = (
        await session.execute(
            select(Deuda, ConceptoPago.nombre)
            .join(ConceptoPago, ConceptoPago.id == Deuda.concepto_id)
            .where(Deuda.id == deuda_id, Deuda.persona_id == persona_id)
            .with_for_update(of=Deuda)
        )
    ).one_or_none()
    if fila is None:
        raise DeudaNoEncontrada
    deuda, concepto = fila
    if await _esta_pagada(session, deuda.id):
        raise DeudaPagada
    if deuda.stripe_checkout_session_id:
        anterior = await pasarela.ver_sesion(deuda.stripe_checkout_session_id)
        if anterior.estado == "complete":
            raise PagoEnConfirmacion
        if anterior.estado == "open":
            return cast(str, anterior.url)
    sesion = await pasarela.crear_sesion(
        cliente_id=await identidad.cliente_de_pagos(
            session, persona_id, pasarela.crear_cliente
        ),
        concepto=concepto,
        monto_centimos=deuda.monto_centimos,
        moneda=deuda.moneda,
    )
    deuda.stripe_checkout_session_id = sesion.id
    await session.commit()
    return cast(str, sesion.url)
