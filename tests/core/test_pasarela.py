import json
from typing import Any
from urllib.parse import parse_qs

import pytest
import stripe

from app.core import pasarela
from app.core.config import settings


@pytest.mark.parametrize(
    ("clave", "aviso", "esperado"),
    [
        (None, "whsec_falso", False),
        ("sk_test_falsa", None, False),
        ("sk_live_falsa", "whsec_falso", False),
        ("rk_live_falsa", "whsec_falso", False),
        ("sk_test_falsa", "whsec_falso", True),
        ("rk_test_falsa", "whsec_falso", True),
    ],
)
def test_disponible_solo_con_claves_de_prueba(
    monkeypatch: pytest.MonkeyPatch,
    clave: str | None,
    aviso: str | None,
    esperado: bool,
):
    monkeypatch.setattr(settings, "stripe_secret_key", clave)
    monkeypatch.setattr(settings, "stripe_webhook_secret", aviso)
    assert pasarela.disponible() is esperado


@pytest.mark.anyio
async def test_crear_sesion_pide_a_stripe_el_monto_con_tarjeta(
    claves_falsas: None, monkeypatch: pytest.MonkeyPatch
):
    """El SDK de verdad con el transporte HTTP sustituido: no sale a la red."""
    pedidos: list[tuple[str, str, str]] = []

    async def responder(
        _: stripe.HTTPXClient,
        metodo: str,
        url: str,
        headers: Any,
        post_data: str | None = None,
    ) -> tuple[bytes, int, dict[str, str]]:
        pedidos.append((metodo, url, post_data or ""))
        sesion = {
            "id": "cs_test_1",
            "object": "checkout.session",
            "status": "open",
            "url": "https://checkout.stripe.test/cs_test_1",
        }
        return json.dumps(sesion).encode(), 200, {}

    monkeypatch.setattr(stripe.HTTPXClient, "request_async", responder)
    sesion = await pasarela.crear_sesion(
        cliente_id="cus_1", concepto="Carné", monto_centimos=1500, moneda="pen"
    )
    assert sesion == ("cs_test_1", "open", "https://checkout.stripe.test/cs_test_1")
    ((metodo, url, cuerpo),) = pedidos
    assert (metodo, url) == ("post", "https://api.stripe.com/v1/checkout/sessions")
    enviado = parse_qs(cuerpo)
    assert enviado["line_items[0][price_data][unit_amount]"] == ["1500"]
    assert enviado["line_items[0][price_data][currency]"] == ["pen"]
    assert enviado["allowed_payment_method_types[0]"] == ["card"]
    assert enviado["success_url"] == ["http://localhost:5173/deudas?pago=ok"]
