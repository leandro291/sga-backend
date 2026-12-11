"""Secciones y alumnos del docente (RF-24, RF-26 y RF-37) y la fórmula de calificación
(RF-21).

Une la nota (`evaluacion`) y las faltas (`asistencia`) de cada alumno por `detalle_id`:
los dos módulos están en la misma fila de capas y no se importan. Aquí solo se copian
campos, sin reglas de negocio."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel

from app.api.deps import SesionBD, prohibido, requiere_rol
from app.modules.asistencia import service as asistencia
from app.modules.evaluacion import formula
from app.modules.evaluacion import service as evaluacion
from app.modules.evaluacion.schemas import SeccionesDocente, UnidadNota
from app.modules.identidad.schemas import Yo
from app.modules.programacion.exceptions import SinPermiso

router = APIRouter()

SeccionId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class ResumenSeccion(BaseModel):
    alumnos: int
    asistencia_promedio: int
    promedio_parcial: float | None
    clases_registradas: int
    clases_programadas: int


class AlumnoDeSeccion(BaseModel):
    codigo: str
    nombre: str
    unidades: list[UnidadNota]
    promedio: int | None
    faltas: int
    asistencia: int


class AlumnosDeSeccion(BaseModel):
    resumen: ResumenSeccion
    alumnos: list[AlumnoDeSeccion]


@router.get(
    "/docente/secciones",
    response_model=SeccionesDocente,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente."},
    },
)
async def secciones_docente(
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> SeccionesDocente:
    """«Secciones y alumnos», el selector: sus secciones del periodo en curso."""
    return await evaluacion.selector_de_secciones(session, docente.persona_id)


@router.get(
    "/secciones/{seccion_id}/alumnos",
    response_model=AlumnosDeSeccion,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        422: {"description": "El id no es un entero entre 1 y 2^63 - 1."},
    },
)
async def alumnos_de_seccion(
    seccion_id: SeccionId,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> AlumnosDeSeccion:
    """Los alumnos de una sección suya con la nota de cada unidad, el promedio, las
    faltas y el % de asistencia, más el resumen de la sección."""
    try:
        notas = await evaluacion.alumnos_con_notas(
            session, docente.persona_id, seccion_id
        )
    except SinPermiso as e:
        raise prohibido() from e
    faltas = await asistencia.asistencia_de_seccion(
        session, seccion_id, [(a.detalle_id, a.grupo_id) for a in notas.alumnos]
    )
    return AlumnosDeSeccion(
        resumen=ResumenSeccion(
            alumnos=len(notas.alumnos),
            asistencia_promedio=faltas.asistencia_promedio,
            promedio_parcial=notas.promedio_parcial,
            clases_registradas=faltas.clases_registradas,
            clases_programadas=faltas.clases_programadas,
        ),
        alumnos=[
            AlumnoDeSeccion(
                codigo=a.codigo,
                nombre=a.nombre,
                unidades=a.unidades,
                promedio=a.promedio,
                faltas=faltas.alumnos[a.detalle_id].faltas,
                asistencia=faltas.alumnos[a.detalle_id].porcentaje,
            )
            for a in notas.alumnos
        ],
    )


@router.get(
    "/secciones/{seccion_id}/formula",
    response_model=formula.Formula,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        422: {"description": "El id no es un entero entre 1 y 2^63 - 1."},
    },
)
async def ver_formula(
    seccion_id: SeccionId,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> formula.Formula:
    """La fórmula del promedio final de una sección suya, qué filas están bloqueadas
    y qué evaluaciones se pueden agregar."""
    try:
        return await formula.formula_de_seccion(session, docente.persona_id, seccion_id)
    except SinPermiso as e:
        raise prohibido() from e


@router.put(
    "/secciones/{seccion_id}/formula",
    response_model=formula.Formula,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        409: {"description": "Toca una unidad cerrada o quita una con notas."},
        422: {"description": "Los pesos no suman 100, o un peso o código no vale."},
    },
)
async def guardar_formula(
    seccion_id: SeccionId,
    nueva: formula.FormulaNueva,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> formula.Formula:
    """Reemplaza la fórmula de una sección suya con la lista completa; nombre y unidad
    de cada evaluación los pone el backend."""
    try:
        return await formula.guardar_formula(
            session, docente.persona_id, seccion_id, nueva
        )
    except SinPermiso as e:
        raise prohibido() from e
    except formula.FormulaBloqueada as e:
        raise HTTPException(409, str(e)) from e
    except formula.FormulaInvalida as e:
        raise HTTPException(422, str(e)) from e
