from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.models import Aula, Sede


async def nombre_sede(session: AsyncSession, sede_id: int) -> str:
    return (await session.get_one(Sede, sede_id)).nombre


async def nombres_de_aulas(session: AsyncSession, ids: list[int]) -> dict[int, str]:
    """El nombre de cada aula por su `id`; `{}` sin ids."""
    filas = await session.execute(select(Aula.id, Aula.nombre).where(Aula.id.in_(ids)))
    return {i: nombre for i, nombre in filas}
