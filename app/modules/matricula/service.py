from collections import defaultdict
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica import service as estructura_academica
from app.modules.matricula import schemas
from app.modules.matricula.exceptions import SinPeriodo
from app.modules.matricula.models import DetalleMatricula, Estudiante, Matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.planes_estudio.service import CursoDelPlan
from app.modules.programacion import service as programacion
from app.modules.programacion.schemas import PeriodoMatricula, SeccionOfertada


async def es_estudiante(session: AsyncSession, persona_id: int) -> bool:
    return await session.get(Estudiante, persona_id) is not None


async def estudiante_de(session: AsyncSession, matricula_id: int) -> int | None:
    """El `persona_id` del estudiante de la matrícula, o `None` si no existe."""
    matricula = await session.get(Matricula, matricula_id)
    return matricula.estudiante_id if matricula else None


async def _periodo(session: AsyncSession) -> PeriodoMatricula:
    periodo = await programacion.periodo_de_matricula(session)
    if periodo is None:
        raise SinPeriodo
    return periodo


async def _matricula_de(
    session: AsyncSession, persona_id: int, periodo_id: int
) -> Matricula | None:
    return await session.scalar(
        select(Matricula).where(
            Matricula.estudiante_id == persona_id, Matricula.periodo_id == periodo_id
        )
    )


async def _secciones_de(session: AsyncSession, matricula: Matricula | None) -> set[int]:
    if matricula is None:
        return set()
    return set(
        await session.scalars(
            select(DetalleMatricula.seccion_id).where(
                DetalleMatricula.matricula_id == matricula.id
            )
        )
    )


async def _oferta(
    session: AsyncSession, estudiante: Estudiante, periodo_id: int
) -> tuple[list[CursoDelPlan], set[int], dict[int, list[SeccionOfertada]]]:
    """Cursos del plan sin aprobar, cursos aprobados y secciones de cada habilitado.

    Aprobado = de una matrícula completada de otro periodo; habilitado = con todos sus
    prerrequisitos aprobados.
    """
    completadas = (
        select(DetalleMatricula.seccion_id)
        .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
        .where(
            Matricula.estudiante_id == estudiante.persona_id,
            Matricula.estado == "completado",
            Matricula.periodo_id != periodo_id,
        )
    )
    aprobados = await programacion.cursos_de_secciones(
        session, list(await session.scalars(completadas))
    )
    pendientes = [
        c
        for c in await planes_estudio.cursos_del_plan(session, estudiante.plan_id)
        if c.id not in aprobados
    ]
    habilitados = [
        c.id for c in pendientes if all(r.id in aprobados for r in c.requisitos)
    ]
    por_curso: dict[int, list[SeccionOfertada]] = defaultdict(list)
    for seccion in await programacion.secciones_de(session, periodo_id, habilitados):
        por_curso[seccion.curso_id].append(seccion)
    return pendientes, aprobados, por_curso


async def ver_matricula(session: AsyncSession, persona_id: int) -> schemas.Matricula:
    """La matrícula del periodo que se matricula; no escribe nada."""
    periodo = await _periodo(session)
    estudiante = await session.get_one(Estudiante, persona_id)
    matricula = await _matricula_de(session, persona_id, periodo.id)
    pendientes, aprobados, por_curso = await _oferta(session, estudiante, periodo.id)
    ofertadas = [s.id for secciones in por_curso.values() for s in secciones]
    ocupados = dict(
        (
            await session.execute(
                select(DetalleMatricula.seccion_id, func.count())
                .where(DetalleMatricula.seccion_id.in_(ofertadas))
                .group_by(DetalleMatricula.seccion_id)
            )
        )
        .tuples()
        .all()
    )
    elegidas = await _secciones_de(session, matricula)
    return schemas.Matricula(
        periodo=periodo.codigo,
        plazo_inicio=periodo.plazo_inicio,
        plazo_fin=periodo.plazo_fin,
        plan=await planes_estudio.nombre_plan(session, estudiante.plan_id),
        sede=await estructura_academica.nombre_sede(session, estudiante.sede_id),
        deuda_pendiente=estudiante.deuda_pendiente,
        numero=matricula.numero if matricula else None,
        estado=cast(schemas.EstadoMatricula | None, matricula and matricula.estado),
        cursos=[
            schemas.CursoMatricula(
                codigo=c.codigo,
                nombre=c.nombre,
                creditos=c.creditos,
                condicion=cast(schemas.Condicion, c.condicion),
                ciclo=c.ciclo,
                requisitos=[
                    schemas.RequisitoCurso(codigo=r.codigo, aprobado=r.id in aprobados)
                    for r in c.requisitos
                ],
                habilitado=all(r.id in aprobados for r in c.requisitos),
                elegida=next((s.id for s in por_curso[c.id] if s.id in elegidas), None),
                secciones=[
                    schemas.SeccionDisponible(
                        id=s.id,
                        codigo=s.codigo,
                        ocupados=ocupados.get(s.id, 0),
                        cupo=s.cupo,
                        bloques=s.bloques,
                    )
                    for s in por_curso[c.id]
                ],
            )
            for c in pendientes
        ],
    )
