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


class PeriodoAsistencia(BaseModel):
    codigo: str
    inicio: date
    fin: date


class Totales(BaseModel):
    """Las marcas guardadas del alumno, no las programadas."""

    A: int
    T: int
    F: int
    J: int


class SemanaDeAlumno(BaseModel):
    """Una clase del bloque en una semana: su marca (`None` = futura o sin registrar)
    y `ahora` si ya empezó y no terminó."""

    semana: int
    fecha: date
    marca: Literal["A", "T", "F", "J"] | None
    ahora: bool


class BloqueDeAlumno(BaseModel):
    horario_id: int
    tipo: Literal["T", "P", "L"]
    grupo: str | None
    dia: int
    inicio: time
    fin: time
    aula: str
    semanas: list[SemanaDeAlumno]


class SeccionAsistencia(BaseModel):
    """Un curso del alumno: sus totales, el % y la inhabilitación de la regla 8 y su
    marca en cada clase. Los bloques son los de la sección y los de su grupo."""

    id: int
    curso_codigo: str
    curso_nombre: str
    seccion: str
    programadas: int
    totales: Totales
    porcentaje: int
    inhabilitado: bool
    bloques: list[BloqueDeAlumno]


class AsistenciaEstudiante(BaseModel):
    """`periodo` es `None` si no hay periodo en curso; `semana_actual` va de 1 a 16 o
    es `None` fuera de ellas. Las secciones van por código de curso."""

    periodo: PeriodoAsistencia | None
    semana_actual: int | None
    secciones: list[SeccionAsistencia]
