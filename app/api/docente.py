"""Secciones y alumnos del docente (RF-24, RF-26 y RF-37), la fórmula de calificación
(RF-21), las notas (RF-22 y RF-47) y la asistencia por sesión (RF-26 y RF-27).

Une la nota (`evaluacion`) y las faltas (`asistencia`) de cada alumno por `detalle_id`:
los dos módulos están en la misma fila de capas y no se importan. Aquí solo se copian
campos, sin reglas de negocio."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel

from app.api.deps import SesionBD, prohibido, requiere_rol
from app.modules.asistencia import service as asistencia
from app.modules.asistencia import sesiones
from app.modules.asistencia.schemas import SesionDetalle, SesionesDeSeccion
from app.modules.evaluacion import formula, notas, publicacion
from app.modules.evaluacion import service as evaluacion
from app.modules.evaluacion.schemas import SeccionesDocente, UnidadNota
from app.modules.identidad.schemas import Yo
from app.modules.programacion.exceptions import SinPermiso

router = APIRouter()

SeccionId = Annotated[int, Path(ge=1, le=2**63 - 1)]
UnidadNumero = Annotated[int, Path(ge=1, le=4)]
HorarioId = Annotated[int, Path(ge=1, le=2**63 - 1)]
Semana = Annotated[int, Path(ge=1, le=16)]
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


@router.get(
    "/secciones/{seccion_id}/notas",
    response_model=notas.RegistroDeNotas,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        422: {"description": "El id no es un entero entre 1 y 2^63 - 1."},
    },
)
async def ver_notas(
    seccion_id: SeccionId,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> notas.RegistroDeNotas:
    """Las notas de cada alumno de una sección suya por evaluación, su promedio final y
    qué evaluaciones se pueden editar."""
    try:
        return await notas.registro_de_notas(session, docente.persona_id, seccion_id)
    except SinPermiso as e:
        raise prohibido() from e


@router.put(
    "/secciones/{seccion_id}/notas",
    response_model=notas.RegistroDeNotas,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        409: {"description": "Una celda no es de la unidad vigente o está publicada."},
        422: {"description": "Una nota, evaluación o alumno no vale."},
    },
)
async def guardar_notas(
    seccion_id: SeccionId,
    nuevas: notas.NotasNuevas,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> notas.RegistroDeNotas:
    """Guarda las celdas cambiadas (`nota` vacía = borrar) de una sección suya. Todo o
    nada: con una celda inválida o bloqueada no se guarda ninguna."""
    try:
        return await notas.guardar_notas(
            session, docente.persona_id, seccion_id, nuevas
        )
    except SinPermiso as e:
        raise prohibido() from e
    except notas.NotaBloqueada as e:
        raise HTTPException(409, str(e)) from e
    except notas.NotaInvalida as e:
        raise HTTPException(422, str(e)) from e


@router.get(
    "/secciones/{seccion_id}/notas/excel",
    response_class=Response,
    responses={
        200: {
            "description": "El Excel de las notas de la sección.",
            "content": {_XLSX: {"schema": {"type": "string", "format": "binary"}}},
        },
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        422: {"description": "El id no es un entero entre 1 y 2^63 - 1."},
    },
)
async def notas_excel(
    seccion_id: SeccionId,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> Response:
    """Las notas de una sección suya, en Excel."""
    try:
        xlsx, nombre = await notas.notas_xlsx(session, docente.persona_id, seccion_id)
    except SinPermiso as e:
        raise prohibido() from e
    return Response(
        xlsx,
        media_type=_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.post(
    "/secciones/{seccion_id}/unidades/{numero}/publicar",
    response_model=notas.RegistroDeNotas,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        409: {
            "description": "No es la unidad vigente, ya está publicada o venció, "
            "no tiene evaluaciones o la sección no tiene alumnos."
        },
        422: {"description": "El id o el número de unidad no valen."},
    },
)
async def publicar_unidad(
    seccion_id: SeccionId,
    numero: UnidadNumero,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> notas.RegistroDeNotas:
    """Publica la unidad vigente de una sección suya: sus notas pasan a verlas los
    alumnos y la unidad se bloquea; las notas que falten quedan en blanco y cuentan 0.
    No se puede deshacer desde la app."""
    try:
        return await publicacion.publicar_unidad(
            session, docente.persona_id, seccion_id, numero
        )
    except SinPermiso as e:
        raise prohibido() from e
    except publicacion.NoSePuedePublicar as e:
        raise HTTPException(409, str(e)) from e


@router.get(
    "/secciones/{seccion_id}/sesiones",
    response_model=SesionesDeSeccion,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        422: {"description": "El id no es un entero entre 1 y 2^63 - 1."},
    },
)
async def ver_sesiones(
    seccion_id: SeccionId,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> SesionesDeSeccion:
    """Las sesiones (clases de cada semana) de una sección suya, con su estado."""
    try:
        return await sesiones.sesiones_de_seccion(
            session, docente.persona_id, seccion_id
        )
    except SinPermiso as e:
        raise prohibido() from e


@router.get(
    "/secciones/{seccion_id}/sesiones/{horario_id}/{semana}",
    response_model=SesionDetalle,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {
            "description": "No es docente, o la sección o la sesión no existen o no "
            "son suyas."
        },
        422: {"description": "El id no vale o la semana no es de 1 a 16."},
    },
)
async def ver_sesion(
    seccion_id: SeccionId,
    horario_id: HorarioId,
    semana: Semana,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> SesionDetalle:
    """Una sesión de una sección suya con sus alumnos, la marca de cada uno y sus
    faltas del curso."""
    try:
        return await sesiones.sesion_de_seccion(
            session, docente.persona_id, seccion_id, horario_id, semana
        )
    except SinPermiso as e:
        raise prohibido() from e


@router.put(
    "/secciones/{seccion_id}/sesiones/{horario_id}/{semana}",
    response_model=SesionDetalle,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {
            "description": "No es docente, o la sección o la sesión no existen o no "
            "son suyas."
        },
        409: {"description": "La sesión no empezó o no es del periodo en curso."},
        422: {
            "description": "Falta, sobra o se repite un alumno, o una marca no vale."
        },
    },
)
async def guardar_sesion(
    seccion_id: SeccionId,
    horario_id: HorarioId,
    semana: Semana,
    nuevas: sesiones.MarcasNuevas,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> SesionDetalle:
    """Guarda o corrige la asistencia de una sesión ya empezada: una marca por cada
    alumno. Todo o nada: con una marca inválida no se guarda ninguna."""
    try:
        return await sesiones.guardar_sesion(
            session, docente.persona_id, seccion_id, horario_id, semana, nuevas
        )
    except SinPermiso as e:
        raise prohibido() from e
    except sesiones.SesionBloqueada as e:
        raise HTTPException(409, str(e)) from e
    except sesiones.MarcasInvalidas as e:
        raise HTTPException(422, str(e)) from e
