from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.main import app
from app.modules.identidad.service import enlazar_usuario
from app.modules.matricula.models import Estudiante
from app.seed import datos
from app.seed.clerk import organizacion_raiz

pytestmark = pytest.mark.anyio

FijarDeuda = Callable[[str, bool], Awaitable[None]]


async def _deuda(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/deuda")
    finally:
        app.dependency_overrides.clear()


async def test_alejandra_debe_2027a_y_ve_sus_seis_pagos(cuentas: Any):
    r = await _deuda(cuentas[0])
    assert r.status_code == 200
    cuenta = r.json()
    (pendiente,) = cuenta["pendientes"]
    assert cuenta["deuda_pendiente"] is True
    assert pendiente == {
        "id": pendiente["id"],
        "concepto": "Derecho de matrícula",
        "periodo": "2027A",
        "emitida_el": "2026-12-02",
        "vence_el": "2027-03-26",
        "dias_para_vencer": 113,
        "monto_centimos": 12000,
        "codigo_pago": f"{datos.ALEJANDRA}-27A-0001",
    }
    assert [p["recibo"] for p in cuenta["pagos"]] == [
        recibo for _, _, _, recibo in datos.PAGOS_ALEJANDRA
    ]
    assert cuenta["pagos"][2] == {
        "fecha": "2026-03-20",
        "concepto": "Carné universitario",
        "periodo": None,
        "recibo": "R-0045-104477",
        "monto_centimos": 1500,
    }


async def test_otro_estudiante_solo_ve_lo_suyo(
    sesion_demo: AsyncSession, fijar_deuda: FijarDeuda
):
    codigo = "2415210302"
    otro = await sesion_demo.scalar(
        select(Estudiante.persona_id).where(Estudiante.codigo == codigo)
    )
    assert otro is not None
    raiz = await organizacion_raiz(sesion_demo)
    await enlazar_usuario(sesion_demo, otro, "user_o", "estudiante", raiz)
    await sesion_demo.commit()
    await fijar_deuda(codigo, False)

    cuenta = (await _deuda({"sub": "user_o", "external_id": str(otro)})).json()

    assert (cuenta["deuda_pendiente"], cuenta["pendientes"]) == (False, [])
    assert [(p["fecha"], p["periodo"]) for p in cuenta["pagos"]] == [
        ("2026-12-03", "2027A")
    ]


async def test_docente_recibe_403(cuentas: Any):
    assert (await _deuda(cuentas[1])).status_code == 403


async def test_sin_token_recibe_401():
    assert (await _deuda(None)).status_code == 401
