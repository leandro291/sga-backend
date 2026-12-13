import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.constancias.models import Documento
from app.modules.constancias.service import emitir_documento

pytestmark = pytest.mark.anyio


async def _get(codigo: str):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        return await ac.get(f"/api/v1/verificar/{codigo}")


async def test_verificar_sin_token_da_solo_titular_y_fecha(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    documento = await emitir_documento(
        sesion_demo, matricula_2026b_alejandra, usuario_id=None
    )
    codigo = documento.codigo_verificacion
    await sesion_demo.commit()
    try:
        r = await _get(codigo)
    finally:
        await sesion_demo.execute(
            delete(Documento).where(Documento.matricula_id == matricula_2026b_alejandra)
        )
        await sesion_demo.execute(
            delete(Auditoria).where(Auditoria.tabla == "documento")
        )
        await sesion_demo.commit()
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo.keys() == {"titular", "emitido_en"}
    assert cuerpo["titular"] == "Alejandra Quispe Huamán"
    assert cuerpo["emitido_en"].startswith("2026-12-03T")
    assert cuerpo["emitido_en"].endswith("-05:00")


async def test_verificar_codigo_inexistente_responde_404():
    r = await _get("0000000000000000")
    assert r.status_code == 404
    assert r.json() == {"detail": "No existe un documento con ese código."}


async def test_verificar_codigo_con_byte_nulo_responde_404():
    r = await _get("a%00b")
    assert r.status_code == 404
    assert r.json() == {"detail": "No existe un documento con ese código."}
