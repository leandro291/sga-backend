"""La asistencia vista por el alumno (RF-26): para el periodo en curso, cada curso suyo
con sus totales A/T/F/J, su % y su marca en cada clase. Solo lee."""

from collections import Counter
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, ahora, hoy
from app.modules.asistencia.models import Asistencia
from app.modules.asistencia.schemas import (
    AsistenciaEstudiante,
    BloqueDeAlumno,
    PeriodoAsistencia,
    SeccionAsistencia,
    SemanaDeAlumno,
    Totales,
)
from app.modules.asistencia.service import SEMANAS, asistencia_de_seccion
from app.modules.asistencia.sesiones import _empieza
from app.modules.matricula import service as matricula
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion
from app.modules.programacion.schemas import HorarioDeSeccion, PeriodoProgramado

_Marcas = dict[tuple[int, int, int], str]  # (detalle, horario, semana) → estado


def _semana_actual(periodo: PeriodoProgramado) -> int | None:
    """La semana de clases de hoy (1 a 16), o `None` fuera de ellas."""
    numero = (hoy() - periodo.inicio).days // 7 + 1
    return numero if 1 <= numero <= SEMANAS else None


def _bloque(
    periodo: PeriodoProgramado,
    h: HorarioDeSeccion,
    detalle: int,
    marcas: _Marcas,
    ya: datetime,
) -> BloqueDeAlumno:
    def semana(n: int) -> SemanaDeAlumno:
        empieza = _empieza(periodo, h, n)
        termina = datetime.combine(empieza.date(), h.fin, LIMA)
        return SemanaDeAlumno.model_validate(
            {
                "semana": n,
                "fecha": empieza.date(),
                "marca": marcas.get((detalle, h.id, n)),
                "ahora": empieza <= ya < termina,
            }
        )

    return BloqueDeAlumno(
        horario_id=h.id,
        tipo=h.tipo,
        grupo=h.grupo,
        dia=h.dia,
        inicio=h.inicio,
        fin=h.fin,
        aula=h.aula,
        semanas=[semana(n) for n in range(1, SEMANAS + 1)],
    )


async def asistencia_del_estudiante(
    session: AsyncSession, persona_id: int
) -> AsistenciaEstudiante:
    """Los cursos de su matrícula `completado` del periodo en curso, por código de
    curso. Los % y la inhabilitación salen de `asistencia_de_seccion` (regla 8)."""
    actual = await programacion.periodo_actual(session)
    if actual is None:
        return AsistenciaEstudiante(periodo=None, semana_actual=None, secciones=[])
    (periodo,) = await programacion.periodos_por_id(session, [actual.id])
    detalles = await matricula.detalles_matriculados(session, persona_id, periodo.id)
    secciones = await programacion.secciones_por_id(session, list(detalles))
    cursos = [s.curso_id for s in secciones]
    codigos = await planes_estudio.codigos_de_cursos(session, cursos)
    nombres = await planes_estudio.nombres_de_cursos(session, cursos)
    marcas: _Marcas = {
        (detalle, horario, semana): estado
        for detalle, horario, semana, estado in await session.execute(
            select(
                Asistencia.detalle_id,
                Asistencia.horario_id,
                Asistencia.semana,
                Asistencia.estado,
            ).where(Asistencia.detalle_id.in_([d for d, _ in detalles.values()]))
        )
    }
    ya = ahora()
    resultado: list[SeccionAsistencia] = []
    # ponytail: unas consultas por sección (~5); juntarlas si pesan
    for s in sorted(secciones, key=lambda s: (codigos[s.curso_id], s.codigo)):
        detalle, grupo = detalles[s.id]
        regla = (
            await asistencia_de_seccion(session, s.id, [(detalle, grupo)])
        ).alumnos[detalle]
        cuenta = Counter(e for (d, _, _), e in marcas.items() if d == detalle)
        resultado.append(
            SeccionAsistencia(
                id=s.id,
                curso_codigo=codigos[s.curso_id],
                curso_nombre=nombres[s.curso_id],
                seccion=s.codigo,
                programadas=regla.programadas,
                totales=Totales(
                    A=cuenta["A"], T=cuenta["T"], F=cuenta["F"], J=cuenta["J"]
                ),
                porcentaje=regla.porcentaje,
                inhabilitado=regla.inhabilitado,
                bloques=[
                    _bloque(periodo, h, detalle, marcas, ya)
                    for h in await programacion.bloques_del_alumno(session, s.id, grupo)
                ],
            )
        )
    return AsistenciaEstudiante(
        periodo=PeriodoAsistencia(
            codigo=periodo.codigo, inicio=periodo.inicio, fin=periodo.fin
        ),
        semana_actual=_semana_actual(periodo),
        secciones=resultado,
    )
