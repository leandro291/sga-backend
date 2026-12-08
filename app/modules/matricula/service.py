from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante


async def es_estudiante(session: AsyncSession, persona_id: int) -> bool:
    return await session.get(Estudiante, persona_id) is not None
