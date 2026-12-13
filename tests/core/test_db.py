import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.db import engine


@pytest.mark.anyio
async def test_el_pool_se_recupera_si_el_servidor_cierra_su_conexion():
    await engine.dispose(close=False)  # descarta conexiones de otro bucle de eventos
    async with engine.connect() as conexion:
        pid = await conexion.scalar(text("SELECT pg_backend_pid()"))
    otro = create_async_engine(settings.database_url, poolclass=NullPool)
    async with otro.connect() as conexion:
        # Con plazo (ms), espera a que la conexión quede cerrada.
        matar = text("SELECT pg_terminate_backend(:pid, 5000)")
        assert await conexion.scalar(matar, {"pid": pid})
    async with engine.connect() as conexion:
        assert await conexion.scalar(text("SELECT 1")) == 1
    await engine.dispose()
