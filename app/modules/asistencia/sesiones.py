"""La asistencia por sesión (RF-26 y RF-27): las clases de una sección, la lista de
alumnos de cada una con su marca y el guardado de esas marcas.

Una sesión es un bloque de horario en una semana (`horario_id`, `semana`). En teoría la
toman todos los alumnos de la sección; en práctica o laboratorio, solo los de su
grupo."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA, ahora
from app.modules.asistencia.models import Asistencia
from app.modules.asistencia.schemas import (
    AlumnoDeSesion,
    Sesion,
    SesionDetalle,
    SesionesDeSeccion,
)
from app.modules.asistencia.service import SEMANAS, asistencia_de_seccion
from app.modules.matricula import service as matricula
from app.modules.matricula.schemas import AlumnoMatriculado
from app.modules.programacion import service as programacion
from app.modules.programacion.exceptions import SinPermiso
from app.modules.programacion.schemas import HorarioDeSeccion, PeriodoProgramado

_ID = 2**63 - 1


class SesionBloqueada(Exception):
    """La sesión todavía no empieza o no es del periodo en curso."""


class MarcasInvalidas(Exception):
    """Faltan alumnos de la sesión, sobra uno, hay uno repetido o no hay marcas."""


class MarcaNueva(BaseModel):
    detalle_id: int = Field(ge=1, le=_ID)
    estado: Literal["A", "T", "F", "J"]


class MarcasNuevas(BaseModel):
    marcas: list[MarcaNueva] = Field(max_length=5000)


def _empieza(periodo: PeriodoProgramado, h: HorarioDeSeccion, semana: int) -> datetime:
    """El inicio de la clase: el lunes del periodo + 7 días por semana + el día."""
    fecha = periodo.inicio + timedelta(weeks=semana - 1, days=h.dia - 1)
    return datetime.combine(fecha, h.inicio, LIMA)


def _sesion(
    periodo: PeriodoProgramado,
    h: HorarioDeSeccion,
    semana: int,
    marcadas: int,
    ya: datetime,
) -> Sesion:
    empieza = _empieza(periodo, h, semana)
    termina = datetime.combine(empieza.date(), h.fin, LIMA)
    return Sesion(
        horario_id=h.id,
        semana=semana,
        tipo=h.tipo,
        grupo=h.grupo,
        fecha=empieza.date(),
        inicio=h.inicio,
        fin=h.fin,
        aula=h.aula,
        estado="registrada"
        if marcadas
        else "programada"
        if empieza > ya
        else "pendiente",
        ahora=empieza <= ya < termina,
    )


async def sesiones_de_seccion(
    session: AsyncSession, persona_id: int, seccion_id: int
) -> SesionesDeSeccion:
    """Las 16 semanas de cada bloque de una sección suya, por semana, día y hora de
    inicio. `SinPermiso` si no existe o es ajena."""
    base = await programacion.horarios_de_seccion(session, persona_id, seccion_id)
    marcadas = {
        (horario, semana): n
        for horario, semana, n in await session.execute(
            select(Asistencia.horario_id, Asistencia.semana, func.count())
            .where(Asistencia.horario_id.in_([h.id for h in base.horarios]))
            .group_by(Asistencia.horario_id, Asistencia.semana)
        )
    }
    ya = ahora()
    return SesionesDeSeccion(
        sesiones=[
            _sesion(base.periodo, h, semana, marcadas.get((h.id, semana), 0), ya)
            for semana in range(1, SEMANAS + 1)
            for h in base.horarios
        ]
    )


async def _bloque(
    session: AsyncSession, persona_id: int, seccion_id: int, horario_id: int
) -> tuple[PeriodoProgramado, HorarioDeSeccion]:
    """El periodo y el bloque, si es de esa sección; si no, `SinPermiso`."""
    base = await programacion.horarios_de_seccion(session, persona_id, seccion_id)
    h = next((h for h in base.horarios if h.id == horario_id), None)
    if h is None:
        raise SinPermiso
    return base.periodo, h


async def _alumnos(
    session: AsyncSession, seccion_id: int, h: HorarioDeSeccion
) -> list[AlumnoMatriculado]:
    """Teoría: todos los de la sección; práctica o laboratorio: los de ese grupo."""
    todos = await matricula.alumnos_de_seccion(session, seccion_id)
    return [a for a in todos if h.grupo_id is None or a.grupo_id == h.grupo_id]


async def _detalle(
    session: AsyncSession,
    seccion_id: int,
    periodo: PeriodoProgramado,
    h: HorarioDeSeccion,
    semana: int,
) -> SesionDetalle:
    alumnos = await _alumnos(session, seccion_id, h)
    fila = Asistencia.horario_id == h.id, Asistencia.semana == semana
    marcas = {
        detalle: estado
        for detalle, estado in await session.execute(
            select(Asistencia.detalle_id, Asistencia.estado).where(*fila)
        )
    }
    cursos = await asistencia_de_seccion(
        session, seccion_id, [(a.detalle_id, a.grupo_id) for a in alumnos]
    )
    return SesionDetalle(
        **_sesion(periodo, h, semana, len(marcas), ahora()).model_dump(),
        registrada_en=await session.scalar(
            select(func.max(Asistencia.registrada_en)).where(*fila)
        ),
        marcados=sum(a.detalle_id in marcas for a in alumnos),
        alumnos=[
            AlumnoDeSesion.model_validate(
                {
                    "detalle_id": a.detalle_id,
                    "codigo": a.codigo,
                    "nombre": a.nombre,
                    "estado": marcas.get(a.detalle_id),
                    "faltas": cursos.alumnos[a.detalle_id].faltas,
                    "programadas": cursos.alumnos[a.detalle_id].programadas,
                    "inhabilitado": cursos.alumnos[a.detalle_id].inhabilitado,
                }
            )
            for a in alumnos
        ],
    )


async def sesion_de_seccion(
    session: AsyncSession,
    persona_id: int,
    seccion_id: int,
    horario_id: int,
    semana: int,
) -> SesionDetalle:
    """Una sesión con sus alumnos y la marca de cada uno. `SinPermiso` si la sección
    no existe, es ajena o el horario no es de ella."""
    periodo, h = await _bloque(session, persona_id, seccion_id, horario_id)
    return await _detalle(session, seccion_id, periodo, h, semana)


def _validar(nuevas: MarcasNuevas, alumnos: set[int]) -> list[dict[str, int | str]]:
    """Una marca por alumno de la sesión, ni más ni menos, o `MarcasInvalidas`."""
    por_alumno: dict[int, str] = {}
    for m in nuevas.marcas:
        if m.detalle_id in por_alumno:
            raise MarcasInvalidas("Hay un alumno repetido.")
        por_alumno[m.detalle_id] = m.estado
    if not por_alumno.keys() <= alumnos:
        raise MarcasInvalidas("Hay un alumno que no es de esta sesión.")
    if not por_alumno or por_alumno.keys() != alumnos:
        raise MarcasInvalidas("Marca a todos los alumnos de la sesión.")
    return [{"detalle_id": d, "estado": e} for d, e in por_alumno.items()]


async def guardar_sesion(
    session: AsyncSession,
    persona_id: int,
    seccion_id: int,
    horario_id: int,
    semana: int,
    nuevas: MarcasNuevas,
) -> SesionDetalle:
    """Guarda o corrige la asistencia de una sesión ya empezada del periodo en curso,
    todo o nada en una transacción. `registrada_en` cambia solo en las marcas nuevas o
    cambiadas. Errores: `SinPermiso`, `SesionBloqueada` y `MarcasInvalidas`."""
    periodo, h = await _bloque(session, persona_id, seccion_id, horario_id)
    ya = ahora()
    if not periodo.inicio <= ya.date() <= periodo.fin:
        raise SesionBloqueada("Solo se modifica la asistencia del periodo en curso.")
    if _empieza(periodo, h, semana) > ya:
        raise SesionBloqueada("Esta sesión todavía no empieza.")
    alumnos = await _alumnos(session, seccion_id, h)
    filas = _validar(nuevas, {a.detalle_id for a in alumnos})
    upsert = insert(Asistencia).values(
        [
            {**f, "horario_id": h.id, "semana": semana, "registrada_en": ya}
            for f in filas
        ]
    )
    await session.execute(
        upsert.on_conflict_do_update(
            index_elements=["horario_id", "semana", "detalle_id"],
            set_={
                "estado": upsert.excluded.estado,
                "registrada_en": upsert.excluded.registrada_en,
            },
            where=Asistencia.estado != upsert.excluded.estado,
        )
    )
    await session.commit()
    return await _detalle(session, seccion_id, periodo, h, semana)
