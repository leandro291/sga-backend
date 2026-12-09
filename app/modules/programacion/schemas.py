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
    """El periodo que se matricula, su tope de créditos y su plazo (`matricula`)."""

    id: int
    codigo: str
    max_creditos: int
    plazo_inicio: date
    plazo_fin: date


class PeriodoEnCurso(BaseModel):
    """El periodo que contiene a `hoy()`."""

    id: int
    codigo: str


class Bloque(BaseModel):
    tipo: Literal["T", "P", "L"]
    dia: int
    inicio: time
    fin: time


class GrupoOfertado(BaseModel):
    """Un grupo de laboratorio o práctica con sus propios bloques."""

    id: int
    codigo: str
    cupo: int
    bloques: list[Bloque]


class SeccionOfertada(BaseModel):
    """Una sección del periodo: sus bloques (sin los de sus grupos) y sus grupos."""

    id: int
    curso_id: int
    codigo: str
    cupo: int
    grupos: list[GrupoOfertado]
    bloques: list[Bloque]


class ClaseProgramada(BaseModel):
    """Un bloque de horario de un día, con su curso y su sección o grupo."""

    curso_id: int
    seccion: str
    grupo: str | None
    tipo: Literal["T", "P", "L"]
    inicio: time
    fin: time
    aula_id: int
