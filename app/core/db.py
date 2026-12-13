from datetime import datetime

from sqlalchemy import BIGINT, TIMESTAMP, MetaData
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

# Neon suspende el cómputo sin actividad y cierra las conexiones del pool: cada una se
# prueba al tomarla y, si está muerta, se abre otra en vez de fallar la petición.
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    # Nombres estables: una migración futura cambia una restricción por su nombre.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {int: BIGINT, datetime: TIMESTAMP(timezone=True)}
