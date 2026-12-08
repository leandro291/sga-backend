import re

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.constancias.models import Documento
from app.modules.constancias.pdf import generar_pdf, qr_svg
from app.modules.constancias.service import emitir_documento

pytestmark = pytest.mark.anyio


async def test_emite_el_documento_y_genera_su_pdf_con_qr(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    codigo = await emitir_documento(sesion_demo, matricula_2026b_alejandra)
    pdf = await generar_pdf("base.html", qr=qr_svg(codigo))
    assert pdf.startswith(b"%PDF-")
    fila = select(Documento).where(Documento.codigo_verificacion == codigo)
    assert await sesion_demo.scalar(fila) is not None


async def test_emitir_es_idempotente(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    primero = await emitir_documento(sesion_demo, matricula_2026b_alejandra)
    assert await emitir_documento(sesion_demo, matricula_2026b_alejandra) == primero
    filas = select(func.count()).where(
        Documento.matricula_id == matricula_2026b_alejandra
    )
    assert await sesion_demo.scalar(filas) == 1


async def test_el_codigo_tiene_16_hexadecimales(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    codigo = await emitir_documento(sesion_demo, matricula_2026b_alejandra)
    assert re.fullmatch(r"[0-9a-f]{16}", codigo)
