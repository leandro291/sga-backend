from datetime import date, time
from typing import Literal

from pydantic import BaseModel

from app.modules.programacion.schemas import Bloque

Condicion = Literal["obligatorio", "electivo"]
EstadoMatricula = Literal["borrador", "completado"]


class GrupoDisponible(BaseModel):
    id: int
    codigo: str
    libres: int
    cupo: int
    bloques: list[Bloque]


class SeccionDisponible(BaseModel):
    """`bloques` son los de la sección; los de cada grupo van en su grupo."""

    id: int
    codigo: str
    libres: int
    cupo: int
    bloques: list[Bloque]
    grupos: list[GrupoDisponible]


class Eleccion(BaseModel):
    """Una sección y su grupo de laboratorio o práctica (`null` si no tiene grupos)."""

    seccion: int
    grupo: int | None


class RequisitoCurso(BaseModel):
    codigo: str
    aprobado: bool


class CursoMatricula(BaseModel):
    """Un curso que el estudiante puede matricular, con sus secciones del periodo."""

    codigo: str
    nombre: str
    creditos: int
    condicion: Condicion
    ciclo: int
    requisitos: list[RequisitoCurso]
    elegida: Eleccion | None
    secciones: list[SeccionDisponible]


class Cruce(BaseModel):
    """Dos cursos elegidos con bloques que se pisan; `inicio` abre el cruce."""

    cursos: list[str]
    dia: int
    inicio: time


class CorrequisitoFaltante(BaseModel):
    curso: str
    requiere: str


class Validacion(BaseModel):
    """Lo que el borrador cumple hoy; una lista vacía = la regla se cumple."""

    creditos: int
    cruces: list[Cruce]
    sin_cupo: list[str]
    correquisitos: list[CorrequisitoFaltante]


class Matricula(BaseModel):
    """La matrícula del estudiante en el periodo que se matricula; `numero` y `estado`
    son `null` hasta que guarda por primera vez."""

    periodo: str
    plazo_inicio: date
    plazo_fin: date
    plan: str
    sede: str
    deuda_pendiente: bool
    max_creditos: int
    validacion: Validacion
    numero: str | None
    estado: EstadoMatricula | None
    cursos: list[CursoMatricula]


class Borrador(BaseModel):
    """Las secciones elegidas con su grupo, todas: reemplazan a las guardadas."""

    secciones: list[Eleccion]


EstadoClase = Literal["terminada", "ahora", "pendiente"]


class ClaseDeHoy(BaseModel):
    """Una clase del día; `estado` lo calcula el back con la hora de `ahora()`."""

    curso: str
    tipo: Literal["T", "P", "L"]
    inicio: time
    fin: time
    aula: str
    seccion: str
    grupo: str | None
    estado: EstadoClase


class MatriculaActual(BaseModel):
    """La matrícula del estudiante en el periodo en curso."""

    numero: str
    estado: EstadoMatricula
    cursos: int
    plan: str


class SiguienteMatricula(BaseModel):
    """El periodo que se matricula, con su plazo; `estado` es `null` si no empezó."""

    periodo: str
    plazo_inicio: date
    plazo_fin: date
    estado: EstadoMatricula | None


class InicioEstudiante(BaseModel):
    """Lo que pinta la portada del estudiante. `periodo` y `matricula` son `null`
    sin periodo en curso (y `matricula` también sin matrícula en él); `siguiente`,
    sin periodo de matrícula. Las clases salen solo de una matrícula completada."""

    fecha: date
    hora: time
    periodo: str | None
    clases: list[ClaseDeHoy]
    matricula: MatriculaActual | None
    deuda_pendiente: bool
    siguiente: SiguienteMatricula | None


class CursoConstancia(BaseModel):
    """Un curso de la constancia; `bloques` son los de la sección y los de su grupo,
    por día y hora."""

    codigo: str
    nombre: str
    creditos: int
    seccion: str
    grupo: str | None
    bloques: list[Bloque]


class DatosConstancia(BaseModel):
    """Lo de la constancia que sabe `matricula`; el nombre del titular lo pone
    `constancias`."""

    matricula_id: int
    numero: str
    periodo: str
    codigo_estudiante: str
    plan: str
    sede: str
    cursos: list[CursoConstancia]
    total_creditos: int


EstadoPeriodo = Literal["en_curso", "finalizado"]


class BloqueCursado(Bloque):
    """Un bloque del horario con su aula; `grupo` es `null` si es de toda la sección."""

    aula: str
    grupo: str | None


class CursoCursado(BaseModel):
    """Un curso matriculado; `horario` va por día y hora."""

    codigo: str
    nombre: str
    seccion: str
    docente: str
    enlace_clase: str | None
    horario: list[BloqueCursado]


class PeriodoCursado(BaseModel):
    """Un periodo ya empezado con matrícula completada; `estado` sale de `hoy()`."""

    codigo: str
    inicio: date
    fin: date
    estado: EstadoPeriodo
    cursos: list[CursoCursado]


class CursosEstudiante(BaseModel):
    """«Mis Cursos»: el periodo actual y los pasados, del más nuevo al más viejo."""

    periodos: list[PeriodoCursado]


class AlumnoMatriculado(BaseModel):
    """Un alumno de una sección: su detalle de matrícula, su grupo (si lo tiene), su
    código y su nombre «Apellidos, Nombres»."""

    detalle_id: int
    grupo_id: int | None
    codigo: str
    nombre: str
