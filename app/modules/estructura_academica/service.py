from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica.models import Aula, Organizacion, Sede


async def nombre_sede(session: AsyncSession, sede_id: int) -> str:
    return (await session.get_one(Sede, sede_id)).nombre


async def nombres_de_aulas(session: AsyncSession, ids: list[int]) -> dict[int, str]:
    """El nombre de cada aula por su `id`; `{}` sin ids."""
    filas = await session.execute(select(Aula.id, Aula.nombre).where(Aula.id.in_(ids)))
    return {i: nombre for i, nombre in filas}


async def organizacion_raiz(session: AsyncSession) -> int:
    """La UNAC: un rol global apunta a la raíz (MODELO-DATOS §4)."""
    raiz = await session.execute(
        select(Organizacion.id).where(Organizacion.padre_id.is_(None))
    )
    return raiz.scalar_one()


async def departamento_id(session: AsyncSession) -> int:
    """El departamento académico de la estructura (el único)."""
    return (
        await session.execute(
            select(Organizacion.id).where(Organizacion.tipo == "departamento")
        )
    ).scalar_one()


async def sede_id(session: AsyncSession) -> int:
    """La sede (la única: Callao)."""
    return (await session.execute(select(Sede.id))).scalar_one()
