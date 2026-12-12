from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel


class AsistenciaAlumno(BaseModel):
    """Faltas (`F`), sesiones programadas del alumno, su asistencia en % (entero) y si
    llegó al 30 % de faltas (inhabilitado)."""

    faltas: int
    programadas: int
    porcentaje: int
    inhabilitado: bool


class AsistenciaDeSeccion(BaseModel):
    """La asistencia de cada alumno por `detalle_id` y el resumen de la sección."""

    alumnos: dict[int, AsistenciaAlumno]
    asistencia_promedio: int
    clases_registradas: int
    clases_programadas: int


class Sesion(BaseModel):
    """Una clase de un bloque en una semana: `programada` aún no empieza, `pendiente`
    ya empezó sin marcas, `registrada` tiene alguna marca; `ahora` = en curso."""

    horario_id: int
    semana: int
    tipo: Literal["T", "P", "L"]
    grupo: str | None
    fecha: date
    inicio: time
    fin: time
    aula: str
    estado: Literal["programada", "pendiente", "registrada"]
    ahora: bool


class SesionesDeSeccion(BaseModel):
    sesiones: list[Sesion]


class AlumnoDeSesion(BaseModel):
    """Un alumno de la sesión con su marca (`None` = sin marca); faltas, programadas
    e inhabilitado son del curso, no de la sesión."""

    detalle_id: int
    codigo: str
    nombre: str
    estado: Literal["A", "T", "F", "J"] | None
    faltas: int
    programadas: int
    inhabilitado: bool


class SesionDetalle(Sesion):
    registrada_en: datetime | None
    marcados: int
    alumnos: list[AlumnoDeSesion]
