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


async def nombre_plan(session: AsyncSession, plan_id: int) -> str:
    return (await session.get_one(PlanEstudios, plan_id)).nombre


async def cursos_del_plan(session: AsyncSession, plan_id: int) -> list[CursoDelPlan]:
    """Cursos del plan por ciclo y código, con sus prerrequisitos (no correquisitos)."""
    cursos = (
        await session.scalars(
            select(Curso)
            .where(Curso.plan_id == plan_id)
            .order_by(Curso.ciclo, Curso.codigo)
        )
    ).all()
    requisitos: dict[int, list[Requisito]] = {c.id: [] for c in cursos}
    filas = await session.execute(
        select(Prerrequisito.curso_id, Curso.id, Curso.codigo)
        .join(Curso, Curso.id == Prerrequisito.requisito_id)
        .where(
            Prerrequisito.curso_id.in_(requisitos),
            Prerrequisito.tipo == "prerrequisito",
        )
        .order_by(Curso.codigo)
    )
    for curso_id, requisito_id, codigo in filas:
        requisitos[curso_id].append(Requisito(requisito_id, codigo))
    return [
        CursoDelPlan(
            c.id, c.codigo, c.nombre, c.creditos, c.condicion, c.ciclo, requisitos[c.id]
        )
        for c in cursos
    ]
