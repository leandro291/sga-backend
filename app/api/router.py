from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SesionBD, prohibido, requiere_rol
from app.api.docente import router as router_docente
from app.api.pagos import router as router_pagos
from app.api.primer_ingreso import usuario_que_se_crea
from app.modules.asistencia.estudiante import asistencia_del_estudiante
from app.modules.asistencia.schemas import AsistenciaEstudiante
from app.modules.constancias import service as constancias
from app.modules.constancias.exceptions import SinReconocimiento
from app.modules.constancias.schemas import Verificacion
from app.modules.evaluacion import avance, calificaciones, merito
from app.modules.evaluacion import service as evaluacion
from app.modules.evaluacion.schemas import (
    CalificacionesEstudiante,
    CursosDeUnPlan,
    MaterialDocente,
    MaterialEstudiante,
    OrdenDeMerito,
    PlanAcademico,
)
from app.modules.identidad.schemas import Yo
from app.modules.matricula import service as matricula
from app.modules.matricula.exceptions import (
    MatriculaCompletada,
    MatriculaConcurrente,
    MatriculaCongelada,
    NoSePuedeMatricular,
    SeccionInvalida,
    SinCupo,
    SinMatriculaCompletada,
    SinPeriodo,
)
from app.modules.matricula.schemas import (
    Borrador,
    CursosEstudiante,
    InicioEstudiante,
    Matricula,
)
from app.modules.programacion import service as programacion
from app.modules.programacion.exceptions import (
    ArchivoInvalido,
    MaterialDuplicado,
    SinPermiso,
    SubidaFallida,
)
from app.modules.programacion.schemas import (
    EnlaceAgregado,
    InicioDocente,
    MaterialRenombrado,
    MaterialSubido,
    NuevoEnlace,
    TituloNuevo,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(router_docente)
api_router.include_router(router_pagos)


class Salud(BaseModel):
    api: Literal["ok"]
    base_datos: Literal["ok", "error"]


@api_router.get("/salud", response_model=Salud, responses={503: {"model": Salud}})
async def salud(session: SesionBD, response: Response) -> Salud:
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        response.status_code = 503
        return Salud(api="ok", base_datos="error")
    return Salud(api="ok", base_datos="ok")


@api_router.get(
    "/yo",
    response_model=Yo,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "Sin rol, rol distinto al registrado o correo no válido."},
        503: {
            "description": "Sin periodo de matrícula, sin concepto de matrícula o sin "
            "códigos de estudiante libres este año: no se pudo crear el registro."
        },
    },
)
async def yo(usuario: Annotated[Yo, Depends(usuario_que_se_crea)]) -> Yo:
    """La persona que inició sesión y sus roles (el front los usa para sus menús). Es
    el único endpoint que crea: en el primer ingreso con `rol` en Clerk, crea la
    persona, su subtipo y su cuenta."""
    return usuario


@api_router.get(
    "/verificar/{codigo}",
    response_model=Verificacion,
    responses={404: {"description": "No existe un documento con ese código."}},
)
async def verificar(codigo: str, session: SesionBD) -> Verificacion:
    """Público, sin sesión: de quién es el documento del QR y cuándo se emitió."""
    verificacion = await constancias.verificar(session, codigo)
    if verificacion is None:
        raise HTTPException(404, "No existe un documento con ese código.")
    return verificacion


@api_router.post(
    "/secciones/{seccion_id}/material",
    response_model=MaterialSubido,
    status_code=201,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente, o la sección no existe o no es suya."},
        409: {"description": "Ya hay un material con ese título en esa semana."},
        422: {"description": "Formato no permitido, vacío o de más de 10 MB."},
        502: {"description": "No se pudo subir el archivo. Inténtalo de nuevo."},
    },
)
async def subir_material(
    seccion_id: int,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
    tipo: Annotated[Literal["silabo", "archivo"], Form()],
    archivo: UploadFile,
    semana: Annotated[int | None, Form(ge=1, le=16)] = None,
    titulo: Annotated[str | None, Form(min_length=1, max_length=120)] = None,
) -> MaterialSubido:
    """El docente sube el sílabo (solo PDF; reemplaza al anterior) o un archivo."""
    try:
        return await programacion.subir_material(
            session,
            persona_id=docente.persona_id,
            seccion_id=seccion_id,
            tipo=tipo,
            semana=semana,
            titulo=titulo,
            nombre=archivo.filename or "",
            archivo=archivo.file,
        )
    except SinPermiso as e:
        raise prohibido() from e
    except MaterialDuplicado as e:
        raise HTTPException(409, str(e)) from e
    except ArchivoInvalido as e:
        raise HTTPException(422, str(e)) from e
    except SubidaFallida as e:
        raise HTTPException(
            502, "No se pudo subir el archivo. Inténtalo de nuevo."
        ) from e


_SIN_PERIODO = "No hay un periodo de matrícula."
_COMPLETADA = "La matrícula ya está completada."
_SIN_CONSTANCIA = "No tienes una matrícula completada en ese periodo."
_CONCURRENTE = "Otra matrícula se guardó a la vez; inténtalo de nuevo."
_ERRORES_MATRICULA: dict[int | str, dict[str, str]] = {
    401: {"description": "Inicia sesión para continuar."},
    403: {"description": "No es estudiante."},
    404: {"description": _SIN_PERIODO},
}


@api_router.get("/matricula", response_model=Matricula, responses=_ERRORES_MATRICULA)
async def ver_matricula(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Matricula:
    """La matrícula que le toca: cursos que puede matricular y sus secciones. El
    estudiante nuevo, en el periodo en curso (en vacaciones, el siguiente); los demás,
    en el siguiente. Mientras su matrícula en curso sigue abierta, esa misma, solo
    lectura, con `habilita_desde`."""
    try:
        return await matricula.ver_matricula(
            session,
            estudiante.persona_id,
            await avance.acceso_a_matricula(session, estudiante.persona_id),
        )
    except SinPeriodo as e:
        raise HTTPException(404, _SIN_PERIODO) from e


@api_router.put(
    "/matricula",
    response_model=Matricula,
    responses={
        **_ERRORES_MATRICULA,
        409: {
            "description": "Su matrícula del periodo en curso sigue abierta "
            "(congelada), la matrícula ya está completada, una sección o un grupo "
            "ya no tiene cupo, u otra matrícula se guardó a la vez."
        },
        422: {
            "description": "Sección no disponible, dos de un mismo curso o grupo "
            "que no es de su sección o que falta."
        },
    },
)
async def guardar_borrador(
    borrador: Borrador,
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Matricula:
    """Guarda las secciones y grupos elegidos (la lista completa) como borrador."""
    try:
        return await matricula.guardar_borrador(
            session,
            estudiante.persona_id,
            borrador.secciones,
            await avance.acceso_a_matricula(session, estudiante.persona_id),
        )
    except MatriculaCongelada as e:
        raise HTTPException(409, str(e)) from e
    except SinPeriodo as e:
        raise HTTPException(404, _SIN_PERIODO) from e
    except MatriculaCompletada as e:
        raise HTTPException(409, _COMPLETADA) from e
    except SinCupo as e:
        raise HTTPException(409, str(e)) from e
    except MatriculaConcurrente as e:
        raise HTTPException(409, _CONCURRENTE) from e
    except SeccionInvalida as e:
        raise HTTPException(422, str(e)) from e


@api_router.post(
    "/matricula/completar",
    response_model=Matricula,
    responses={
        **_ERRORES_MATRICULA,
        409: {
            "description": "La matrícula ya está completada o su matrícula del "
            "periodo en curso sigue abierta (congelada)."
        },
        422: {"description": "No cumple las reglas; el texto lista los motivos."},
    },
)
async def completar_matricula(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Matricula:
    """Matricula: pasa el borrador a completado si cumple las reglas, sin vuelta."""
    try:
        return await matricula.completar(
            session,
            estudiante.persona_id,
            await avance.acceso_a_matricula(session, estudiante.persona_id),
        )
    except MatriculaCongelada as e:
        raise HTTPException(409, str(e)) from e
    except SinPeriodo as e:
        raise HTTPException(404, _SIN_PERIODO) from e
    except MatriculaCompletada as e:
        raise HTTPException(409, _COMPLETADA) from e
    except (NoSePuedeMatricular, SeccionInvalida) as e:
        raise HTTPException(422, str(e)) from e


@api_router.get(
    "/estudiante/inicio",
    response_model=InicioEstudiante,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def inicio_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> InicioEstudiante:
    """La portada: clases de hoy, matrícula en curso, deuda y la matrícula que toca."""
    return await matricula.inicio_estudiante(session, estudiante.persona_id)


@api_router.get(
    "/matricula/{periodo}/constancia",
    response_class=Response,
    responses={
        200: {
            "description": "El PDF de la constancia de matrícula, con QR.",
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}}
            },
        },
        **{k: _ERRORES_MATRICULA[k] for k in (401, 403)},
        404: {"description": _SIN_CONSTANCIA},
    },
)
async def constancia_matricula(
    periodo: str,
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Response:
    """La constancia de la matrícula completada de ese periodo (código), en PDF."""
    try:
        pdf, nombre = await constancias.constancia_pdf(
            session, estudiante.persona_id, periodo
        )
    except SinMatriculaCompletada as e:
        raise HTTPException(404, _SIN_CONSTANCIA) from e
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nombre}"'},
    )


@api_router.get(
    "/estudiante/cursos",
    response_model=CursosEstudiante,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def cursos_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> CursosEstudiante:
    """«Mis Cursos»: los cursos del periodo actual y de los pasados."""
    return await matricula.cursos_del_estudiante(session, estudiante.persona_id)


@api_router.get(
    "/estudiante/calificaciones",
    response_model=CalificacionesEstudiante,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def calificaciones_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> CalificacionesEstudiante:
    """«Registro de Calificaciones»: cada nota guardada, la de cada unidad completa y
    el promedio."""
    return await calificaciones.calificaciones_del_estudiante(
        session, estudiante.persona_id
    )


@api_router.get(
    "/estudiante/merito",
    response_model=OrdenDeMerito,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def merito_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> OrdenDeMerito:
    """«Orden de Mérito»: su puesto y promedio ponderado por periodo, y el acumulado."""
    return await merito.orden_de_merito(session, estudiante.persona_id)


@api_router.get(
    "/estudiante/plan-academico",
    response_model=PlanAcademico,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def plan_academico_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> PlanAcademico:
    """«Plan Académico»: su plan ciclo por ciclo con el estado de cada curso."""
    return await avance.plan_academico(session, estudiante.persona_id)


_SIN_PLAN = "Ese plan de estudios no existe en tu carrera."


@api_router.get(
    "/estudiante/planes/{plan_id}",
    response_model=CursosDeUnPlan,
    responses={
        **{k: _ERRORES_MATRICULA[k] for k in (401, 403)},
        404: {"description": _SIN_PLAN},
    },
)
async def cursos_de_un_plan(
    plan_id: int,
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> CursosDeUnPlan:
    """Los cursos de un plan de su carrera (`planes[].id`), sin estados."""
    cursos = await avance.cursos_de_un_plan(session, estudiante.persona_id, plan_id)
    if cursos is None:
        raise HTTPException(404, _SIN_PLAN)
    return cursos


_SIN_RECONOCIMIENTO = "No figuras entre los tres primeros puestos de ese periodo."


@api_router.get(
    "/estudiante/merito/{periodo}/reconocimiento",
    response_class=Response,
    responses={
        200: {
            "description": "El PDF del reconocimiento al mérito, sin QR.",
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}}
            },
        },
        **{k: _ERRORES_MATRICULA[k] for k in (401, 403)},
        404: {"description": _SIN_RECONOCIMIENTO},
    },
)
async def reconocimiento_estudiante(
    periodo: str,
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Response:
    """El reconocimiento al mérito de ese periodo (código), en PDF; solo el podio."""
    try:
        pdf, nombre = await constancias.reconocimiento_pdf(
            session, estudiante.persona_id, periodo
        )
    except SinReconocimiento as e:
        raise HTTPException(404, _SIN_RECONOCIMIENTO) from e
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{nombre}"'},
    )


@api_router.get(
    "/estudiante/material",
    response_model=MaterialEstudiante,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def material_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> MaterialEstudiante:
    """«Sílabo y material»: los cursos que lleva en el periodo en curso."""
    return await evaluacion.material_del_estudiante(session, estudiante.persona_id)


@api_router.get(
    "/estudiante/asistencia",
    response_model=AsistenciaEstudiante,
    responses={k: _ERRORES_MATRICULA[k] for k in (401, 403)},
)
async def asistencia_estudiante(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> AsistenciaEstudiante:
    """«Registro de asistencia»: totales, % y marca por clase de los cursos que lleva
    en el periodo en curso."""
    return await asistencia_del_estudiante(session, estudiante.persona_id)


_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_SIN_HORARIO = "No tienes clases en este periodo."


@api_router.get(
    "/estudiante/horario/excel",
    response_class=Response,
    responses={
        200: {
            "description": "El Excel del horario del periodo en curso.",
            "content": {_XLSX: {"schema": {"type": "string", "format": "binary"}}},
        },
        **{k: _ERRORES_MATRICULA[k] for k in (401, 403)},
        404: {"description": _SIN_HORARIO},
    },
)
async def horario_excel(
    session: SesionBD,
    estudiante: Annotated[Yo, Depends(requiere_rol("estudiante"))],
) -> Response:
    """El horario del periodo en curso, en Excel."""
    try:
        xlsx, nombre = await matricula.horario_xlsx(session, estudiante.persona_id)
    except SinMatriculaCompletada as e:
        raise HTTPException(404, _SIN_HORARIO) from e
    return Response(
        xlsx,
        media_type=_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@api_router.get(
    "/docente/inicio",
    response_model=InicioDocente,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente."},
    },
)
async def inicio_docente(
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> InicioDocente:
    """La portada: sus secciones, sus clases de hoy y el calendario académico."""
    return await programacion.inicio_docente(session, docente.persona_id)


@api_router.get(
    "/docente/material",
    response_model=MaterialDocente,
    responses={
        401: {"description": "Inicia sesión para continuar."},
        403: {"description": "No es docente."},
    },
)
async def material_docente(
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> MaterialDocente:
    """«Material de clase»: sus secciones del periodo en curso, con sílabo y semanas."""
    return await evaluacion.material_del_docente(session, docente.persona_id)


_ERRORES_MATERIAL: dict[int | str, dict[str, str]] = {
    401: {"description": "Inicia sesión para continuar."},
    403: {"description": "No es docente, o el material no existe o no es suyo."},
}
_TITULO_REPETIDO = {"description": "Ya hay un material con ese título en esa semana."}


@api_router.post(
    "/secciones/{seccion_id}/material/enlaces",
    response_model=EnlaceAgregado,
    status_code=201,
    responses={
        **_ERRORES_MATERIAL,
        409: _TITULO_REPETIDO,
        422: {"description": "Título vacío o dirección que no empieza con https://."},
    },
)
async def agregar_enlace(
    seccion_id: int,
    datos: NuevoEnlace,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> EnlaceAgregado:
    """El docente agrega un enlace o una grabación a una semana de su sección."""
    try:
        return await programacion.agregar_enlace(
            session,
            persona_id=docente.persona_id,
            seccion_id=seccion_id,
            **datos.model_dump(),
        )
    except SinPermiso as e:
        raise prohibido() from e
    except MaterialDuplicado as e:
        raise HTTPException(409, str(e)) from e
    except ArchivoInvalido as e:
        raise HTTPException(422, str(e)) from e


@api_router.patch(
    "/material/{material_id}",
    response_model=MaterialRenombrado,
    responses={
        **_ERRORES_MATERIAL,
        409: _TITULO_REPETIDO,
        422: {"description": "Título vacío, o es el sílabo (no se renombra)."},
    },
)
async def renombrar_material(
    material_id: int,
    datos: TituloNuevo,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> MaterialRenombrado:
    """El docente cambia el título de un material suyo."""
    try:
        return await programacion.renombrar_material(
            session,
            persona_id=docente.persona_id,
            material_id=material_id,
            titulo=datos.titulo,
        )
    except SinPermiso as e:
        raise prohibido() from e
    except MaterialDuplicado as e:
        raise HTTPException(409, str(e)) from e
    except ArchivoInvalido as e:
        raise HTTPException(422, str(e)) from e


@api_router.delete(
    "/material/{material_id}",
    status_code=204,
    responses={
        **_ERRORES_MATERIAL,
        422: {"description": "Es el sílabo: no se quita, se reemplaza."},
    },
)
async def quitar_material(
    material_id: int,
    session: SesionBD,
    docente: Annotated[Yo, Depends(requiere_rol("docente"))],
) -> None:
    """El docente quita un material suyo (el sílabo no: se reemplaza)."""
    try:
        await programacion.quitar_material(
            session, persona_id=docente.persona_id, material_id=material_id
        )
    except SinPermiso as e:
        raise prohibido() from e
    except ArchivoInvalido as e:
        raise HTTPException(422, str(e)) from e
