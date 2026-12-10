from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class PeriodoDocente(BaseModel):
    codigo: str
    inicio: date
    fin: date


class SilaboDocente(BaseModel):
    id: int
    formato: str
    bytes: int
    publicado_en: datetime
    url: str


class UnidadDocente(BaseModel):
    numero: int
    nombre: str


class MaterialSemana(BaseModel):
    id: int
    tipo: Literal["archivo", "enlace", "grabacion"]
    titulo: str
    formato: str | None
    bytes: int | None
    publicado_en: datetime
    url: str


class SemanaDocente(BaseModel):
    """Una semana de clases: `desde` es el lunes y `hasta`, el sábado."""

    numero: int
    desde: date
    hasta: date
    tema: str | None
    material: list[MaterialSemana]


class SeccionMaterial(BaseModel):
    id: int
    curso_codigo: str
    curso_nombre: str
    seccion: str
    silabo: SilaboDocente | None
    unidades: list[UnidadDocente]
    semanas: list[SemanaDocente]


class MaterialDocente(BaseModel):
    """«Material de clase»: las secciones del docente en el periodo en curso."""

    periodo: PeriodoDocente | None
    semana_actual: int | None
    docente: str
    secciones: list[SeccionMaterial]
