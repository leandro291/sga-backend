"""Registro de Calificaciones del estudiante (RF-24): cada nota guardada, la de cada
unidad y el promedio final. Solo lee: el acta se deriva del calendario, no se crea."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.evaluacion import formula
from app.modules.evaluacion.models import Calificacion
from app.modules.evaluacion.schemas import (
    CalificacionesEstudiante,
    CursoCalificado,
    EvaluacionCalificada,
    PeriodoCalificado,
    UnidadCalificada,
)
from app.modules.evaluacion.service import notas_de_detalles
from app.modules.identidad import service as identidad
from app.modules.matricula import service as matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion


async def calificaciones_del_estudiante(
    session: AsyncSession, persona_id: int
) -> CalificacionesEstudiante:
    """Sus periodos ya empezados y el visible (matrícula `completado`), del más nuevo
    al más viejo, con sus cursos por código: la nota de cada evaluación guardada, la de
    U1 a U4 solo con todas las suyas, la fórmula y el promedio final, que sale solo
    cuando cada unidad con evaluaciones está completa o vencida. Solo lee."""
    ciclos = dict(await matricula.periodos_del_estudiante(session, persona_id))
    visible = await matricula.periodo_visible(session, persona_id)
    periodos: list[PeriodoCalificado] = []
    # ponytail: varias consultas por periodo (unos 5) y por sección; juntarlas si pesan.
    for p in await programacion.periodos_por_id(session, list(ciclos)):
        if p.inicio > hoy() and not (visible and p.id == visible.id):
            continue
        matriculados = await matricula.detalles_matriculados(session, persona_id, p.id)
        detalles = {s: detalle for s, (detalle, _) in matriculados.items()}
        secciones = await programacion.secciones_por_id(session, list(detalles))
        notas = await notas_de_detalles(
            session, p.id, {d: s for s, d in detalles.items()}
        )
        limites = await programacion.fechas_limite(session, p.id)
        # Un detalle por sección: `evaluacion_id` no se repite entre sus notas.
        filas = await session.execute(
            select(Calificacion.evaluacion_id, Calificacion.nota).where(
                Calificacion.detalle_id.in_(detalles.values())
            )
        )
        propias = {i: float(nota) for i, nota in filas}
        ids = [s.curso_id for s in secciones]
        codigos = await planes_estudio.codigos_de_cursos(session, ids)
        nombres = await planes_estudio.nombres_de_cursos(session, ids)
        docentes = await identidad.nombres_de_docentes(
            session, [s.docente_id for s in secciones]
        )
        cursos: list[CursoCalificado] = []
        for s in sorted(secciones, key=lambda s: codigos[s.curso_id]):
            evaluaciones = await formula.evaluaciones_de(session, s.id)
            por_unidad, promedio = notas[detalles[s.id]]
            unidades = [
                UnidadCalificada(
                    numero=n,
                    nota=None if (nota := por_unidad[n]) is None else float(nota),
                    vencida=n in limites and limites[n] < hoy(),
                    limite=limites.get(n),
                )
                for n in range(1, 5)
            ]
            con_evaluaciones = {e.unidad_numero for e in evaluaciones}
            pendiente = any(
                u.nota is None and not u.vencida and u.numero in con_evaluaciones
                for u in unidades
            )
            cursos.append(
                CursoCalificado(
                    codigo=codigos[s.curso_id],
                    nombre=nombres[s.curso_id],
                    seccion=s.codigo,
                    docente=docentes[s.docente_id],
                    unidades=unidades,
                    evaluaciones=[
                        EvaluacionCalificada(
                            codigo=e.codigo,
                            nombre=e.nombre,
                            unidad=e.unidad_numero,
                            peso=e.peso,
                            nota=propias.get(e.id),
                        )
                        for e in evaluaciones
                    ],
                    promedio=None if pendiente else promedio,
                )
            )
        periodos.append(
            PeriodoCalificado(
                periodo=p.codigo,
                estado="finalizado" if p.fin < hoy() else "en_curso",
                cursos=cursos,
            )
        )
    return CalificacionesEstudiante(periodos=periodos)
