import re

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auditoria.models import Auditoria
from app.modules.constancias.models import Documento
from app.modules.constancias.pdf import generar_pdf, qr_svg
from app.modules.constancias.service import constancia_pdf, emitir_documento

pytestmark = pytest.mark.anyio


async def test_emite_el_documento_y_genera_su_pdf_con_qr(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    codigo = (
        await emitir_documento(sesion_demo, matricula_2026b_alejandra, usuario_id=None)
    ).codigo_verificacion
    pdf = await generar_pdf("base.html", qr=qr_svg(codigo))
    assert pdf.startswith(b"%PDF-")
    fila = select(Documento).where(Documento.codigo_verificacion == codigo)
    assert await sesion_demo.scalar(fila) is not None


async def test_emitir_es_idempotente_y_audita_solo_la_primera_vez(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    primero = await emitir_documento(
        sesion_demo, matricula_2026b_alejandra, usuario_id=None
    )
    segundo = await emitir_documento(
        sesion_demo, matricula_2026b_alejandra, usuario_id=None
    )
    assert segundo.codigo_verificacion == primero.codigo_verificacion
    filas = select(func.count()).where(
        Documento.matricula_id == matricula_2026b_alejandra
    )
    assert await sesion_demo.scalar(filas) == 1
    auditadas = select(func.count()).where(
        Auditoria.tabla == "documento",
        Auditoria.registro_id == matricula_2026b_alejandra,
        Auditoria.accion == "crear",
    )
    assert await sesion_demo.scalar(auditadas) == 1


async def test_el_codigo_tiene_16_hexadecimales(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    documento = await emitir_documento(
        sesion_demo, matricula_2026b_alejandra, usuario_id=None
    )
    assert re.fullmatch(r"[0-9a-f]{16}", documento.codigo_verificacion)


async def test_constancia_pdf_de_alejandra_crea_su_documento(
    sesion_demo: AsyncSession,
    matricula_2026b_alejandra: int,
    cuentas: tuple[dict[str, str], dict[str, str]],
    documentos_limpios: None,
):
    pdf, nombre = await constancia_pdf(
        sesion_demo, int(cuentas[0]["external_id"]), "2026B"
    )
    assert pdf.startswith(b"%PDF-")
    assert re.fullmatch(r"Constancia_Matricula_2026B_52-\d{7}\.pdf", nombre)
    fila = select(Documento).where(Documento.matricula_id == matricula_2026b_alejandra)
    assert await sesion_demo.scalar(fila) is not None


async def test_cada_periodo_tiene_su_documento_y_su_auditoria(
    sesion_demo: AsyncSession,
    matricula_2026b_alejandra: int,
    completada_2027a_alejandra: int,
    cuentas: tuple[dict[str, str], dict[str, str]],
    documentos_limpios: None,
):
    persona = int(cuentas[0]["external_id"])
    for periodo in ("2026B", "2027A"):
        await constancia_pdf(sesion_demo, persona, periodo)
    await constancia_pdf(sesion_demo, persona, "2027A")  # repetir no duplica
    for matricula in (matricula_2026b_alejandra, completada_2027a_alejandra):
        documentos = select(func.count()).where(Documento.matricula_id == matricula)
        assert await sesion_demo.scalar(documentos) == 1
        auditadas = select(func.count()).where(
            Auditoria.tabla == "documento",
            Auditoria.registro_id == matricula,
            Auditoria.accion == "crear",
        )
        assert await sesion_demo.scalar(auditadas) == 1
