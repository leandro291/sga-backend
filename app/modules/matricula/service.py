from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.models import Estudiante, Matricula


async def es_estudiante(session: AsyncSession, persona_id: int) -> bool:
    return await session.get(Estudiante, persona_id) is not None


async def estudiante_de(session: AsyncSession, matricula_id: int) -> int | None:
    """El `persona_id` del estudiante de la matrícula, o `None` si no existe."""
    matricula = await session.get(Matricula, matricula_id)
    return matricula.estudiante_id if matricula else None
