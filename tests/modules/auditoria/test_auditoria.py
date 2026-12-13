import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auditoria.models import Auditoria
from app.modules.auditoria.service import Cambio, registrar


@pytest.mark.anyio
async def test_registrar_va_en_la_transaccion_del_llamador(sesion_demo: AsyncSession):
    cambios: dict[str, Cambio] = {
        "estado": {"antes": "borrador", "despues": "completado"}
    }
    await registrar(
        sesion_demo,
        usuario_id=None,
        accion="actualizar",
        tabla="matricula",
        registro_id=987654,
        cambios=cambios,
    )
    fila = select(
        Auditoria.usuario_id,
        Auditoria.accion,
        Auditoria.tabla,
        Auditoria.cambios,
        Auditoria.ocurrido_en,
    ).where(Auditoria.registro_id == 987654)

    usuario_id, accion, tabla, guardado, ocurrido_en = (
        await sesion_demo.execute(fila)
    ).one()
    assert (usuario_id, accion, tabla, guardado) == (
        None,
        "actualizar",
        "matricula",
        cambios,
    )
    assert ocurrido_en is not None

    await sesion_demo.rollback()
    assert (await sesion_demo.execute(fila)).first() is None
