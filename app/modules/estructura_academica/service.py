from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.models import Sede


async def nombre_sede(session: AsyncSession, sede_id: int) -> str:
    return (await session.get_one(Sede, sede_id)).nombre
