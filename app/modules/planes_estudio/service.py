from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.planes_estudio.models import Curso, PlanEstudios, Prerrequisito


@dataclass(frozen=True)
class Requisito:
    id: int
    codigo: str


@dataclass(frozen=True)
class CursoDelPlan:
    id: int
    codigo: str
    nombre: str
    creditos: int
    condicion: str
    ciclo: int
    requisitos: list[Requisito]
    correquisitos: list[Requisito]


async def nombre_plan(session: AsyncSession, plan_id: int) -> str:
    return (await session.get_one(PlanEstudios, plan_id)).nombre


async def nombres_de_cursos(session: AsyncSession, ids: list[int]) -> dict[int, str]:
    """El nombre de cada curso por su `id`; `{}` sin ids."""
    filas = await session.execute(
        select(Curso.id, Curso.nombre).where(Curso.id.in_(ids))
    )
    return {i: nombre for i, nombre in filas}


async def codigos_de_cursos(session: AsyncSession, ids: list[int]) -> dict[int, str]:
    """El código de cada curso por su `id` (`ISEE504`); `{}` sin ids."""
    filas = await session.execute(
        select(Curso.id, Curso.codigo).where(Curso.id.in_(ids))
    )
    return {i: codigo for i, codigo in filas}


async def creditos_de_cursos(session: AsyncSession, ids: list[int]) -> dict[int, int]:
    """Los créditos de cada curso por su `id`; `{}` sin ids."""
    filas = await session.execute(
        select(Curso.id, Curso.creditos).where(Curso.id.in_(ids))
    )
    return {i: creditos for i, creditos in filas}


async def cursos_del_plan(session: AsyncSession, plan_id: int) -> list[CursoDelPlan]:
    """Cursos del plan por ciclo y código, con sus prerrequisitos y correquisitos."""
    cursos = (
        await session.scalars(
            select(Curso)
            .where(Curso.plan_id == plan_id)
            .order_by(Curso.ciclo, Curso.codigo)
        )
    ).all()
    requisitos: dict[str, dict[int, list[Requisito]]] = {
        tipo: {c.id: [] for c in cursos} for tipo in ("prerrequisito", "correquisito")
    }
    filas = await session.execute(
        select(Prerrequisito.curso_id, Prerrequisito.tipo, Curso.id, Curso.codigo)
        .join(Curso, Curso.id == Prerrequisito.requisito_id)
        .where(Prerrequisito.curso_id.in_([c.id for c in cursos]))
        .order_by(Curso.codigo)
    )
    for curso_id, tipo, requisito_id, codigo in filas:
        requisitos[tipo][curso_id].append(Requisito(requisito_id, codigo))
    return [
        CursoDelPlan(
            c.id,
            c.codigo,
            c.nombre,
            c.creditos,
            c.condicion,
            c.ciclo,
            requisitos["prerrequisito"][c.id],
            requisitos["correquisito"][c.id],
        )
        for c in cursos
    ]
