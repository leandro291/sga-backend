from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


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


class SeccionEstudiante(SeccionMaterial):
    """Una sección matriculada: cada curso tiene su docente."""

    docente: str


class MaterialEstudiante(BaseModel):
    """«Sílabo y material»: las secciones del estudiante en el periodo en curso."""

    periodo: PeriodoDocente | None
    semana_actual: int | None
    secciones: list[SeccionEstudiante]


class SeccionDocente(BaseModel):
    """Una sección del selector; `dias` va de 1 (lunes) a 7."""

    id: int
    curso_codigo: str
    curso_nombre: str
    seccion: str
    alumnos: int
    dias: list[int]


class SeccionesDocente(BaseModel):
    """«Secciones y alumnos», el selector: las secciones del periodo en curso."""

    periodo: PeriodoDocente | None
    secciones: list[SeccionDocente]


class UnidadNota(BaseModel):
    """La nota de una unidad (0 a 20), o `None` si no hay."""

    numero: int
    nota: float | None


class AlumnoConNotas(BaseModel):
    """Un alumno con la nota de sus 4 unidades y su promedio; `detalle_id` y `grupo_id`
    sirven para unirlo con su asistencia."""

    detalle_id: int
    grupo_id: int | None
    codigo: str
    nombre: str
    unidades: list[UnidadNota]
    promedio: int | None


class NotasDeSeccion(BaseModel):
    """Los alumnos de una sección con sus notas y la media de sus promedios."""

    promedio_parcial: float | None
    alumnos: list[AlumnoConNotas]


class Merito(BaseModel):
    """Su lugar entre quienes cursaron el mismo ciclo en un periodo: `puesto` de
    `total`, su `promedio` ponderado (2 decimales) y si otro comparte ese promedio."""

    puesto: int
    total: int
    promedio: float
    ciclo: int
    empate: bool


class PeriodoMerito(BaseModel):
    """Un periodo del alumno; `merito` es `None` mientras está en curso."""

    periodo: str
    ciclo: int
    merito: Merito | None


class OrdenDeMerito(BaseModel):
    """«Orden de Mérito»: del periodo más nuevo al más viejo."""

    promedio_acumulado: float | None
    periodos: list[PeriodoMerito]


class UnidadCalificada(BaseModel):
    """Una unidad del alumno. `nota` (0 a 20) solo sale si la unidad está `publicada`;
    `sin_publicar` es una unidad vencida que el docente no publicó (cuenta 0) y
    `pendiente`, la que aún no toca o está vigente. `limite` es su `fin_unidad`."""

    numero: int = Field(ge=1, le=4)
    nota: float | None
    estado: Literal["publicada", "sin_publicar", "pendiente"]
    limite: date | None
    publicada_el: date | None


class EvaluacionCalificada(BaseModel):
    """Una evaluación de la fórmula del curso; los pesos suman 100."""

    codigo: str
    nombre: str
    unidad: int
    peso: int


class CursoCalificado(BaseModel):
    """Un curso con sus 4 unidades, su fórmula y su `promedio` final (entero), que solo
    sale con todas las unidades resueltas."""

    codigo: str
    nombre: str
    seccion: str
    docente: str
    unidades: list[UnidadCalificada]
    evaluaciones: list[EvaluacionCalificada]
    promedio: int | None


class PeriodoCalificado(BaseModel):
    periodo: str
    estado: Literal["en_curso", "finalizado"]
    cursos: list[CursoCalificado]


class CalificacionesEstudiante(BaseModel):
    """«Registro de Calificaciones»: sus periodos ya empezados, del más nuevo al más
    viejo."""

    periodos: list[PeriodoCalificado]
