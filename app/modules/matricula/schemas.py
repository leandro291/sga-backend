from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.modules.programacion.schemas import Bloque

Condicion = Literal["obligatorio", "electivo"]
EstadoMatricula = Literal["borrador", "completado"]


class SeccionDisponible(BaseModel):
    id: int
    codigo: str
    ocupados: int
    cupo: int
    bloques: list[Bloque]


class RequisitoCurso(BaseModel):
    codigo: str
    aprobado: bool


class CursoMatricula(BaseModel):
    """Un curso del plan sin aprobar; `secciones` vacía si no está habilitado o no se
    dicta en el periodo."""

    codigo: str
    nombre: str
    creditos: int
    condicion: Condicion
    ciclo: int
    requisitos: list[RequisitoCurso]
    habilitado: bool
    elegida: int | None
    secciones: list[SeccionDisponible]


class Matricula(BaseModel):
    """La matrícula del estudiante en el periodo que se matricula; `numero` y `estado`
    son `null` hasta que guarda por primera vez."""

    periodo: str
    plazo_inicio: date
    plazo_fin: date
    plan: str
    sede: str
    deuda_pendiente: bool
    numero: str | None
    estado: EstadoMatricula | None
    cursos: list[CursoMatricula]


class Borrador(BaseModel):
    """Las secciones elegidas, todas: reemplaza a las guardadas."""

    secciones: list[int]
