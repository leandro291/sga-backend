from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.planes_estudio.models import (
    Curso,
    Equivalencia,
    PlanEstudios,
    Prerrequisito,
)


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
    horas_teoria: int
    horas_practica: int
    horas_laboratorio: int


@dataclass(frozen=True)
class PlanDeLaCarrera:
    id: int
    nombre: str
    resolucion: str
    vigente_desde: str
    estado: str
    cursos: int
    creditos_electivos: int
    propio: bool


@dataclass(frozen=True)
class EquivalenciaDelPlan:
    """El curso del plan y su equivalente (con el nombre de su plan)."""

    curso_id: int
    codigo: str
    nombre: str
    creditos: int
    plan: str
    tipo: str


async def nombre_plan(session: AsyncSession, plan_id: int) -> str:
    return (await session.get_one(PlanEstudios, plan_id)).nombre


async def plan_vigente_reciente(session: AsyncSession) -> int:
    """El `id` del plan vigente con `vigente_desde` más reciente (hoy, el 2026)."""
    return (
        await session.execute(
            select(PlanEstudios.id)
            .where(PlanEstudios.estado == "vigente")
            .order_by(PlanEstudios.vigente_desde.desc(), PlanEstudios.id.desc())
            .limit(1)
        )
    ).scalar_one()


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
            c.horas_teoria,
            c.horas_practica,
            c.horas_laboratorio,
        )
        for c in cursos
    ]


async def planes_de_la_carrera(
    session: AsyncSession, plan_id: int
) -> list[PlanDeLaCarrera]:
    """Los planes de la carrera de ese plan (él incluido, con `propio`), del más viejo
    al más nuevo, con su número de cursos."""
    carrera = (
        select(PlanEstudios.carrera_id)
        .where(PlanEstudios.id == plan_id)
        .scalar_subquery()
    )
    filas = await session.execute(
        select(PlanEstudios, func.count(Curso.id))
        .outerjoin(Curso, Curso.plan_id == PlanEstudios.id)
        .where(PlanEstudios.carrera_id == carrera)
        .group_by(PlanEstudios.id)
        .order_by(PlanEstudios.vigente_desde, PlanEstudios.id)
    )
    return [
        PlanDeLaCarrera(
            p.id,
            p.nombre,
            p.resolucion,
            p.vigente_desde,
            p.estado,
            cursos,
            p.creditos_electivos,
            p.id == plan_id,
        )
        for p, cursos in filas
    ]


async def equivalencias_de(
    session: AsyncSession, plan_id: int
) -> list[EquivalenciaDelPlan]:
    """Las filas de `equivalencia` de los cursos de ese plan, con el curso equivalente y
    su plan; `[]` si el plan no tiene ninguna."""
    curso, equivalente = aliased(Curso), aliased(Curso)
    filas = await session.execute(
        select(
            curso.id,
            equivalente.codigo,
            equivalente.nombre,
            equivalente.creditos,
            PlanEstudios.nombre,
            Equivalencia.tipo,
        )
        .join(curso, curso.id == Equivalencia.curso_id)
        .join(equivalente, equivalente.id == Equivalencia.equivalente_id)
        .join(PlanEstudios, PlanEstudios.id == equivalente.plan_id)
        .where(curso.plan_id == plan_id)
        .order_by(curso.ciclo, curso.codigo)
    )
    return [EquivalenciaDelPlan(*fila) for fila in filas]
