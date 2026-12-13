"""`POST /api/v1/estudiante/deudas/{id}/pagar`, con Stripe sustituido (sin red)."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core import pasarela
from app.core.config import settings
from app.main import app
from app.modules.identidad.models import Persona
from app.modules.pagos.models import Deuda
from app.seed import datos

pytestmark = pytest.mark.anyio

FijarDeuda = Callable[[str, bool], Awaitable[None]]


class StripeFalso:
    def __init__(self) -> None:
        self.clientes: list[tuple[str, str]] = []
        self.sesiones: list[dict[str, Any]] = []
        self.estado = "open"  # el de las sesiones ya creadas
        self.error = False

    async def crear_cliente(self, correo: str, nombre: str) -> str:
        self.clientes.append((correo, nombre))
        return "cus_falso"

    async def crear_sesion(self, **pedido: Any) -> pasarela.Sesion:
        if self.error:
            raise pasarela.FalloPasarela
        self.sesiones.append(pedido)
        return self._sesion(f"cs_falso_{len(self.sesiones)}", "open")

    async def ver_sesion(self, sesion_id: str) -> pasarela.Sesion:
        return self._sesion(sesion_id, self.estado)

    def _sesion(self, sesion_id: str, estado: str) -> pasarela.Sesion:
        url = f"https://stripe.test/{sesion_id}" if estado == "open" else None
        return pasarela.Sesion(sesion_id, estado, url)


@pytest.fixture
def stripe_falso(claves_falsas: None, monkeypatch: pytest.MonkeyPatch) -> StripeFalso:
    falso = StripeFalso()
    for nombre in ("crear_cliente", "crear_sesion", "ver_sesion"):
        monkeypatch.setattr(pasarela, nombre, getattr(falso, nombre))
    return falso


@pytest.fixture
async def deuda(sesion_demo: AsyncSession) -> AsyncIterator[int]:
    """El `id` de la deuda 2027A de Alejandra; al terminar, sin nada de Stripe."""
    codigo = f"{datos.ALEJANDRA}-27A-0001"
    yield (
        await sesion_demo.execute(select(Deuda.id).where(Deuda.codigo_pago == codigo))
    ).scalar_one()
    await sesion_demo.execute(update(Deuda).values(stripe_checkout_session_id=None))
    await sesion_demo.execute(update(Persona).values(stripe_customer_id=None))
    await sesion_demo.commit()


async def _pagar(claims: dict[str, str] | None, deuda_id: int) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.post(f"/api/v1/estudiante/deudas/{deuda_id}/pagar")
    finally:
        app.dependency_overrides.clear()


def _url(numero: int) -> dict[str, str]:
    return {"url": f"https://stripe.test/cs_falso_{numero}"}


async def test_abre_la_pagina_de_pago_y_la_reutiliza(
    cuentas: Any, stripe_falso: StripeFalso, deuda: int, sesion_demo: AsyncSession
):
    for _ in range(2):
        r = await _pagar(cuentas[0], deuda)
        assert (r.status_code, r.json()) == (200, _url(1))
    assert stripe_falso.sesiones == [
        {
            "cliente_id": "cus_falso",
            "concepto": "Derecho de matrícula",
            "monto_centimos": 12000,
            "moneda": "pen",
        }
    ]
    assert [nombre for _, nombre in stripe_falso.clientes] == [
        "Alejandra Quispe Huamán"
    ]
    guardada = select(Deuda.stripe_checkout_session_id).where(Deuda.id == deuda)
    assert await sesion_demo.scalar(guardada) == "cs_falso_1"


async def test_dos_a_la_vez_abren_una_sola_pagina(
    cuentas: Any,
    stripe_falso: StripeFalso,
    deuda: int,
    monkeypatch: pytest.MonkeyPatch,
):
    crear = stripe_falso.crear_sesion

    async def lenta(**pedido: Any) -> pasarela.Sesion:
        await asyncio.sleep(0.2)
        return await crear(**pedido)

    monkeypatch.setattr(pasarela, "crear_sesion", lenta)
    a, b = await asyncio.gather(*(_pagar(cuentas[0], deuda) for _ in range(2)))
    assert a.json() == b.json() == _url(1)
    assert len(stripe_falso.sesiones) == 1


async def test_la_vencida_crea_otra_y_la_completa_espera_el_aviso(
    cuentas: Any, stripe_falso: StripeFalso, deuda: int
):
    await _pagar(cuentas[0], deuda)
    stripe_falso.estado = "expired"
    assert (await _pagar(cuentas[0], deuda)).json() == _url(2)
    assert len(stripe_falso.clientes) == 1

    stripe_falso.estado = "complete"
    r = await _pagar(cuentas[0], deuda)
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Tu pago se está confirmando."},
    )


async def test_pagada_responde_409(
    cuentas: Any, stripe_falso: StripeFalso, deuda: int, fijar_deuda: FijarDeuda
):
    await fijar_deuda(datos.ALEJANDRA, False)
    r = await _pagar(cuentas[0], deuda)
    assert (r.status_code, r.json()) == (409, {"detail": "Esta deuda ya está pagada."})
    assert stripe_falso.sesiones == []


async def test_ajena_o_inexistente_responde_404(
    cuentas: Any, stripe_falso: StripeFalso, deuda: int, sesion_demo: AsyncSession
):
    ajena = await sesion_demo.scalar(
        select(Deuda.id).where(Deuda.codigo_pago == "2415210309-27A-0001")
    )
    assert ajena is not None
    for deuda_id in (ajena, 10**12):
        assert (await _pagar(cuentas[0], deuda_id)).status_code == 404
    assert stripe_falso.sesiones == []


async def test_si_stripe_falla_responde_502_sin_guardar_nada(
    cuentas: Any, stripe_falso: StripeFalso, deuda: int, sesion_demo: AsyncSession
):
    stripe_falso.error = True
    assert (await _pagar(cuentas[0], deuda)).status_code == 502
    guardado = select(Persona.stripe_customer_id).where(
        Persona.id == int(cuentas[0]["external_id"])
    )
    assert await sesion_demo.scalar(guardado) is None


@pytest.mark.parametrize("clave", [None, "sk_live_falsa"])
async def test_sin_claves_de_prueba_responde_503(
    cuentas: Any,
    stripe_falso: StripeFalso,
    deuda: int,
    monkeypatch: pytest.MonkeyPatch,
    clave: str | None,
):
    monkeypatch.setattr(settings, "stripe_secret_key", clave)
    r = await _pagar(cuentas[0], deuda)
    assert (r.status_code, r.json()) == (
        503,
        {"detail": "Los pagos en línea no están configurados."},
    )
    assert stripe_falso.sesiones == []


async def test_docente_403_y_sin_token_401(cuentas: Any, deuda: int):
    assert (await _pagar(cuentas[1], deuda)).status_code == 403
    assert (await _pagar(None, deuda)).status_code == 401
