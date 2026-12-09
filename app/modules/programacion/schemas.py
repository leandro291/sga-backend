from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel


class MaterialSubido(BaseModel):
    """El material recién subido; `url` es la descarga firmada (sin `cloudinary_*`)."""

    id: int
    seccion_id: int
    semana: int | None
    tipo: Literal["silabo", "archivo"]
    titulo: str
    formato: str
    bytes: int
    publicado_en: datetime
    url: str


class PeriodoMatricula(BaseModel):
    """El periodo que se matricula y su plazo (el evento `matricula`)."""

    id: int
    codigo: str
    plazo_inicio: date
    plazo_fin: date


class Bloque(BaseModel):
    tipo: Literal["T", "P", "L"]
    dia: int
    inicio: time
    fin: time


class SeccionOfertada(BaseModel):
    """Una sección del periodo con sus grupos y los bloques de ella y de sus grupos."""

    id: int
    curso_id: int
    codigo: str
    cupo: int
    grupos: list[int]
    bloques: list[Bloque]
