import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.models import Usuario, UsuarioRol
from app.modules.identidad.service import enlazar_usuario
from app.seed.clerk import organizacion_raiz, personas_demo


@pytest.mark.anyio
async def test_enlazar_usuario_es_idempotente(sesion_demo: AsyncSession):
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    raiz = await organizacion_raiz(sesion_demo)
    for _ in range(2):
        await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    for tabla in (Usuario, UsuarioRol):
        filas = await sesion_demo.scalar(select(func.count()).select_from(tabla))
        assert filas == 1
