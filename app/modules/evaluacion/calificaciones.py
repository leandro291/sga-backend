"""Registro de Calificaciones del estudiante (RF-24): lo publicado de cada unidad y el
promedio final. Solo lee: el acta se deriva del calendario, no se crea."""

from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, hoy
from app.modules.evaluacion import formula
from app.modules.evaluacion.models import Evaluacion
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


def _unidad(
    numero: int,
    evaluaciones: list[Evaluacion],
    nota: Decimal | None,
    limite: date | None,
) -> UnidadCalificada:
    """Una unidad es `publicada` si alguna de sus evaluaciones lo está; la nota que el
    docente escribió antes de publicar no se muestra nunca (decisiones 2 y 3)."""
    publicada_en = max(
        (e.publicada_en for e in evaluaciones if e.publicada_en), default=None
    )
    if publicada_en:
        estado = "publicada"
    elif evaluaciones and limite is not None and limite < hoy():
        estado = "sin_publicar"
    else:
        estado = "pendiente"
    return UnidadCalificada(
        numero=numero,
        nota=None if nota is None or estado != "publicada" else float(nota),
        estado=estado,
        limite=limite,
        publicada_el=publicada_en.astimezone(LIMA).date() if publicada_en else None,
    )


async def calificaciones_del_estudiante(
    session: AsyncSession, persona_id: int
) -> CalificacionesEstudiante:
    """Sus periodos ya empezados y el visible (matrícula `completado`), del más nuevo
    al más viejo, con sus cursos por código: la nota de U1 a U4 solo si está publicada,
    la fórmula y el promedio final, que sale solo cuando ninguna unidad con
    evaluaciones está `pendiente`. Solo lee."""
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
                _unidad(
                    n,
                    [e for e in evaluaciones if e.unidad_numero == n],
                    por_unidad[n],
                    limites.get(n),
                )
                for n in range(1, 5)
            ]
            con_evaluaciones = {e.unidad_numero for e in evaluaciones}
            pendiente = any(
                u.estado == "pendiente" and u.numero in con_evaluaciones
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
