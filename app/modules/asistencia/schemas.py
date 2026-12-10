from pydantic import BaseModel


class AsistenciaAlumno(BaseModel):
    """Faltas (`F`), sesiones programadas del alumno y su asistencia en % (entero)."""

    faltas: int
    programadas: int
    porcentaje: int


class AsistenciaDeSeccion(BaseModel):
    """La asistencia de cada alumno por `detalle_id` y el resumen de la sección."""

    alumnos: dict[int, AsistenciaAlumno]
    asistencia_promedio: int
    clases_registradas: int
    clases_programadas: int
