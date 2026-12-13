from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.asistencia.models import Asistencia
from app.modules.asistencia.schemas import AsistenciaAlumno, AsistenciaDeSeccion
from app.modules.programacion import service as programacion

SEMANAS = 16


def esta_inhabilitado(faltas: int, programadas: int) -> bool:
    """Regla 8: al llegar al 30 % de las programadas. Va en enteros, sin redondeo: con
    `porcentaje` (redondeado) 69,6 % de asistencia saldría 70 %."""
    return programadas > 0 and faltas * 10 >= programadas * 3


def _entero(numerador: int, denominador: int) -> int:
    """El cociente redondeado con la mitad hacia arriba."""
    return (2 * numerador + denominador) // (2 * denominador)


async def asistencia_de_seccion(
    session: AsyncSession, seccion_id: int, alumnos: list[tuple[int, int | None]]
) -> AsistenciaDeSeccion:
    """Faltas, sesiones programadas y % de asistencia de cada alumno (`detalle_id`,
    `grupo_id`), más el resumen de la sección. Solo lee.

    Regla 8: las programadas son las 16 semanas de los bloques de su sección y de su
    grupo, no solo las dictadas; solo la `F` es falta (`J` no cuenta y `T` no es falta).
    «Clases registradas» son los `(horario, semana)` con al menos una marca; las
    programadas del resumen suman los bloques de la sección y de todos sus grupos."""
    if not alumnos:
        return AsistenciaDeSeccion(
            alumnos={},
            asistencia_promedio=0,
            clases_registradas=0,
            clases_programadas=0,
        )
    bloques = await programacion.bloques_por_seccion(session, seccion_id)
    detalles = [d for d, _ in alumnos]
    faltas = {
        detalle: n
        for detalle, n in await session.execute(
            select(Asistencia.detalle_id, func.count())
            .where(Asistencia.detalle_id.in_(detalles), Asistencia.estado == "F")
            .group_by(Asistencia.detalle_id)
        )
    }
    registradas = await session.scalar(
        select(func.count()).select_from(
            select(Asistencia.horario_id, Asistencia.semana)
            .where(Asistencia.detalle_id.in_(detalles))
            .distinct()
            .subquery()
        )
    )
    por_alumno: dict[int, AsistenciaAlumno] = {}
    for detalle, grupo in alumnos:
        de_grupo = bloques.grupos[grupo] if grupo is not None else 0
        programadas = SEMANAS * (bloques.seccion + de_grupo)
        n = faltas.get(detalle, 0)
        por_alumno[detalle] = AsistenciaAlumno(
            faltas=n,
            programadas=programadas,
            porcentaje=_entero(100 * (programadas - n), programadas)
            if programadas
            else 100,
            inhabilitado=esta_inhabilitado(n, programadas),
        )
    return AsistenciaDeSeccion(
        alumnos=por_alumno,
        asistencia_promedio=_entero(
            sum(a.porcentaje for a in por_alumno.values()), len(por_alumno)
        ),
        clases_registradas=registradas or 0,
        clases_programadas=SEMANAS * (bloques.seccion + sum(bloques.grupos.values())),
    )
