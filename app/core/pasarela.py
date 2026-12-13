"""Lo único que habla con Stripe, y solo en modo prueba.

El SDK es asíncrono (`create_async`, sobre httpx). Lanza `FalloPasarela` si Stripe
falla y `AvisoInvalido` si un aviso no viene firmado por Stripe.
"""

from functools import cache
from typing import Any, NamedTuple

import stripe

from app.core.config import settings


class FalloPasarela(Exception):
    """Stripe no respondió o rechazó el pedido."""


class AvisoInvalido(Exception):
    """El aviso no trae una firma válida y vigente, o su cuerpo no se entiende."""


class Sesion(NamedTuple):
    """Una página de pago (Checkout Session)."""

    id: str
    estado: str | None  # `open`, `complete` o `expired`
    url: str | None  # solo mientras está `open`


def disponible() -> bool:
    """Con las dos claves y la secreta de prueba: una clave real nunca se usa."""
    clave = settings.stripe_secret_key or ""
    return bool(settings.stripe_webhook_secret) and clave.startswith(
        ("sk_test_", "rk_test_")
    )


@cache
def _cliente(clave: str) -> stripe.StripeClient:
    # Corto a propósito (el SDK trae 80 s): se llama con la fila de la deuda bloqueada.
    return stripe.StripeClient(clave, http_client=stripe.HTTPXClient(timeout=20))


def _stripe() -> stripe.StripeClient:
    if not disponible():
        raise RuntimeError("Sin claves de prueba de Stripe: revisa `disponible()`.")
    return _cliente(settings.stripe_secret_key or "")


async def crear_cliente(correo: str, nombre: str) -> str:
    """El `id` del cliente nuevo en Stripe."""
    try:
        cliente = await _stripe().v1.customers.create_async(
            {"email": correo, "name": nombre}
        )
    except stripe.StripeError as e:
        raise FalloPasarela from e
    return cliente.id


async def crear_sesion(
    *, cliente_id: str, concepto: str, monto_centimos: int, moneda: str
) -> Sesion:
    """Una página de pago nueva, solo con tarjeta; Stripe la vence a las 24 h."""
    retorno = settings.pagos_url_retorno
    try:
        sesion = await _stripe().v1.checkout.sessions.create_async(
            {
                "mode": "payment",
                "customer": cliente_id,
                "allowed_payment_method_types": ["card"],
                "locale": "es-419",
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {
                            "currency": moneda,
                            "unit_amount": monto_centimos,
                            "product_data": {"name": concepto},
                        },
                    }
                ],
                "success_url": f"{retorno}?pago=ok",
                "cancel_url": f"{retorno}?pago=cancelado",
            }
        )
    except stripe.StripeError as e:
        raise FalloPasarela from e
    return Sesion(sesion.id, sesion.status, sesion.url)


async def ver_sesion(sesion_id: str) -> Sesion:
    try:
        sesion = await _stripe().v1.checkout.sessions.retrieve_async(sesion_id)
    except stripe.StripeError as e:
        raise FalloPasarela from e
    return Sesion(sesion.id, sesion.status, sesion.url)


def leer_evento(cuerpo: bytes, firma: str | None) -> dict[str, Any]:
    """El evento de un aviso, tras verificar la firma sobre el cuerpo crudo."""
    try:
        evento = stripe.Webhook.construct_event(
            cuerpo, firma, settings.stripe_webhook_secret
        )
    # `TypeError`: una firma con caracteres que no son ASCII.
    except (stripe.SignatureVerificationError, ValueError, TypeError) as e:
        raise AvisoInvalido from e
    return evento.to_dict()
