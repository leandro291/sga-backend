from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import session_factory


async def obtener_sesion() -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


SesionBD = Annotated[AsyncSession, Depends(obtener_sesion)]
