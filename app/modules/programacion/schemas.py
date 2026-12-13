from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field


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


class PeriodoProgramado(BaseModel):
    """Un periodo con sus fechas de clases."""

    id: int
    codigo: str
    inicio: date
    fin: date


class SeccionDictada(BaseModel):
    """Una sección con quien la dicta y su aula virtual (`null` si no tiene)."""

    id: int
    curso_id: int
    codigo: str
    docente_id: int
    enlace_clase: str | None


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
    """Un bloque de horario, con su día (1 = lunes), su curso y su sección o grupo."""

    curso_id: int
    seccion: str
    grupo: str | None
    tipo: Literal["T", "P", "L"]
    dia: int
    inicio: time
    fin: time
    aula_id: int


class MaterialDeSeccion(BaseModel):
    """Un material de una sección; `semana` es `None` en el sílabo. `url` es la descarga
    firmada en archivos y sílabo, y la propia en enlaces y grabaciones."""

    id: int
    seccion_id: int
    semana: int | None
    tipo: Literal["silabo", "archivo", "enlace", "grabacion"]
    titulo: str
    formato: str | None
    bytes: int | None
    publicado_en: datetime
    url: str


class NuevoEnlace(BaseModel):
    """Entrada de un enlace o una grabación; el título y la dirección los valida el
    servicio, con los textos de la interfaz."""

    tipo: Literal["enlace", "grabacion"]
    semana: int = Field(ge=1, le=16)
    titulo: str
    url: str


class EnlaceAgregado(BaseModel):
    id: int
    seccion_id: int
    semana: int
    tipo: Literal["enlace", "grabacion"]
    titulo: str
    url: str
    publicado_en: datetime


class TituloNuevo(BaseModel):
    titulo: str


class MaterialRenombrado(BaseModel):
    id: int
    titulo: str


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


class BloqueDelDocente(Bloque):
    """Un bloque de horario con su aula y, si es de un grupo, su código (`90G`)."""

    aula: str
    grupo: str | None


class SeccionDelDocente(BaseModel):
    """Una sección que dicta el docente; `bloques` son los horarios de la sección y de
    sus grupos, por día e inicio; `enlace_clase` es su aula virtual."""

    id: int
    curso_codigo: str
    curso_nombre: str
    seccion: str
    enlace_clase: str | None
    bloques: list[BloqueDelDocente]


EstadoEvento = Literal["pasado", "en_curso", "proximo"]


class EventoDeCalendario(BaseModel):
    """Un evento del calendario académico; `estado` sale de `hoy()`."""

    nombre: str
    inicio: date
    fin: date
    estado: EstadoEvento


class InicioDocente(BaseModel):
    """Lo que pinta la portada del docente. Sin periodo en curso, `periodo` es `null` y
    las tres listas van vacías."""

    fecha: date
    hora: time
    periodo: str | None
    secciones: list[SeccionDelDocente]
    clases: list[ClaseDeHoy]
    calendario: list[EventoDeCalendario]


class SeccionPropia(SeccionDictada):
    """Una sección del docente, con el periodo en que se dicta."""

    periodo_id: int


class BloquesDeSeccion(BaseModel):
    """Cuántos horarios (bloques por semana) tiene una sección y cada grupo suyo."""

    seccion: int
    grupos: dict[int, int]


class HorarioDeSeccion(BaseModel):
    """Un bloque de la sección o de uno de sus grupos, con su aula y el código del
    grupo (`None` si es de la sección)."""

    id: int
    grupo_id: int | None
    grupo: str | None
    tipo: Literal["T", "P", "L"]
    dia: int
    inicio: time
    fin: time
    aula: str


class HorariosDeSeccion(BaseModel):
    """El periodo de una sección y todos sus bloques, por día y hora de inicio."""

    periodo: PeriodoProgramado
    horarios: list[HorarioDeSeccion]
