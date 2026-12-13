"""`POST /api/v1/pagos/webhook` con firmas de verdad hechas con un secreto falso."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
import stripe
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.pagos import service as pagos
from app.modules.pagos.models import Deuda, Pago
from app.seed import datos

pytestmark = pytest.mark.anyio

FijarDeuda = Callable[[str, bool], Awaitable[None]]
_SESION = "cs_test_aviso"


@pytest.fixture
async def deuda(
    sesion_demo: AsyncSession, fijar_deuda: FijarDeuda, claves_falsas: None
) -> AsyncIterator[Deuda]:
    """La deuda 2027A de Alejandra, sin pagar y con una página de pago abierta."""
    await fijar_deuda(datos.ALEJANDRA, True)  # al terminar, borra lo que se pague
    codigo = f"{datos.ALEJANDRA}-27A-0001"
    suya = (
        await sesion_demo.execute(select(Deuda).where(Deuda.codigo_pago == codigo))
    ).scalar_one()
    suya.stripe_checkout_session_id = _SESION
    await sesion_demo.commit()
    yield suya
    await sesion_demo.execute(update(Deuda).values(stripe_checkout_session_id=None))
    await sesion_demo.execute(delete(Auditoria).where(Auditoria.tabla == "pago"))
    await sesion_demo.commit()


def _evento(
    tipo: str = "checkout.session.completed",
    sesion: str = _SESION,
    estado: str = "paid",
) -> str:
    objeto = {
        "id": sesion,
        "object": "checkout.session",
        "payment_status": estado,
        "payment_intent": "pi_test_aviso",
        "amount_total": 12000,
        "currency": "pen",
    }
    return json.dumps(
        {"id": "evt_1", "object": "event", "type": tipo, "data": {"object": objeto}}
    )


def _firma(cuerpo: str, secreto: str = "whsec_falso", hace: int = 0) -> str:
    return stripe.WebhookSignature.generate_signature_header(
        cuerpo, secreto, timestamp=int(time.time()) - hace
    )


async def _avisar(cuerpo: str, firma: str | None) -> Response:
    # En bytes: httpx no deja mandar de otra forma la firma que no es ASCII.
    cabeceras = {} if firma is None else {b"Stripe-Signature": firma.encode("latin-1")}
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        return await ac.post("/api/v1/pagos/webhook", content=cuerpo, headers=cabeceras)


async def _pagos(session: AsyncSession, deuda_id: int) -> list[Pago]:
    consulta = select(Pago).where(Pago.deuda_id == deuda_id)
    return list(await session.scalars(consulta))


async def test_deja_pagada_la_deuda_una_sola_vez(
    sesion_demo: AsyncSession, deuda: Deuda, monkeypatch: pytest.MonkeyPatch
):
    cuerpo = _evento()
    esta_pagada = pagos._esta_pagada

    async def con_pausa(session: AsyncSession, deuda_id: int) -> bool:
        # Fuerza el solape: sin la fila bloqueada, los dos verían la deuda sin pagar.
        pagada = await esta_pagada(session, deuda_id)
        await asyncio.sleep(0.2)
        return pagada

    monkeypatch.setattr(pagos, "_esta_pagada", con_pausa)
    # Dos a la vez y uno repetido después.
    a_la_vez = await asyncio.gather(
        *(_avisar(cuerpo, _firma(cuerpo)) for _ in range(2))
    )
    repetido = await _avisar(cuerpo, _firma(cuerpo))
    assert [r.status_code for r in (*a_la_vez, repetido)] == [200, 200, 200]

    (pago,) = await _pagos(sesion_demo, deuda.id)
    assert (pago.estado, pago.monto_centimos, pago.moneda) == (
        "succeeded",
        12000,
        "pen",
    )
    assert pago.stripe_payment_intent_id == "pi_test_aviso"
    assert pago.recibo == f"R-0045-{200_000 + pago.id}"
    assert pago.pagado_en is not None
    assert await pagos.tiene_deuda(sesion_demo, deuda.persona_id) is False
    entradas = list(
        await sesion_demo.scalars(select(Auditoria).where(Auditoria.tabla == "pago"))
    )
    assert [(a.accion, a.registro_id, a.usuario_id) for a in entradas] == [
        ("crear", pago.id, None)
    ]


@pytest.mark.parametrize(
    "firma",
    [
        lambda c: _firma(c, "whsec_otro"),
        lambda c: _firma(c, hace=600),  # más de 5 minutos
        lambda c: _firma(c + " "),  # firmado sobre otro cuerpo
        lambda c: "t=1,v1=ñ",
        lambda c: None,
    ],
    ids=["otro-secreto", "vieja", "otro-cuerpo", "no-ascii", "sin-cabecera"],
)
async def test_firma_mala_responde_400(
    sesion_demo: AsyncSession, deuda: Deuda, firma: Callable[[str], str | None]
):
    cuerpo = _evento()
    assert (await _avisar(cuerpo, firma(cuerpo))).status_code == 400
    assert await _pagos(sesion_demo, deuda.id) == []


@pytest.mark.parametrize(
    "cuerpo",
    [
        _evento(sesion="cs_de_otro"),
        _evento(tipo="checkout.session.expired"),
        _evento(estado="unpaid"),
    ],
    ids=["sesion-desconocida", "otro-evento", "sin-pagar"],
)
async def test_lo_demas_responde_200_sin_cambios(
    sesion_demo: AsyncSession, deuda: Deuda, cuerpo: str
):
    assert (await _avisar(cuerpo, _firma(cuerpo))).status_code == 200
    assert await _pagos(sesion_demo, deuda.id) == []


async def test_sin_claves_responde_503(deuda: Deuda, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "stripe_webhook_secret", None)
    cuerpo = _evento()
    assert (await _avisar(cuerpo, _firma(cuerpo))).status_code == 503
