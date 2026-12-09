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
