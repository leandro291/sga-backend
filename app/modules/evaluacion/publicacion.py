"""Publicar una unidad (RF-22): sus notas pasan a verlas los alumnos y la unidad queda
bloqueada. Solo la unidad vigente por calendario (regla 11); publicar no cambia cuál es
la vigente. Se puede publicar con notas faltantes: quedan en blanco y cuentan 0."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import ahora, hoy
from app.modules.auditoria import service as auditoria
from app.modules.evaluacion import formula, notas
from app.modules.evaluacion.models import Unidad
from app.modules.identidad import service as identidad
from app.modules.matricula import service as matricula
from app.modules.programacion import service as programacion


class NoSePuedePublicar(Exception):
    """La unidad no es la vigente, ya está publicada o venció, o no hay qué publicar."""


async def publicar_unidad(
    session: AsyncSession, persona_id: int, seccion_id: int, numero: int
) -> notas.RegistroDeNotas:
    """Pone `publicada_en` en todas las evaluaciones de la unidad, en una transacción
    con una entrada de auditoría. Errores: `SinPermiso` y `NoSePuedePublicar`; con
    cualquiera, nada cambia."""
    seccion = await programacion.seccion_del_docente(session, persona_id, seccion_id)
    # Con un guardado de notas a la vez: el segundo espera y relee.
    await session.execute(
        select(Unidad.numero)
        .where(Unidad.seccion_id == seccion_id)
        .order_by(Unidad.numero)
        .with_for_update()
    )
    evaluaciones = await formula.evaluaciones_de(session, seccion_id)
    de_unidad = [e for e in evaluaciones if e.unidad_numero == numero]
    if not de_unidad:
        raise NoSePuedePublicar("La unidad no tiene evaluaciones.")
    if any(e.publicada_en for e in de_unidad):
        raise NoSePuedePublicar("La unidad ya está publicada.")
    limites = await programacion.fechas_limite(session, seccion.periodo_id)
    if numero in limites and limites[numero] < hoy():
        raise NoSePuedePublicar("La unidad venció: ya no se puede publicar.")
    if numero != formula.unidad_vigente(limites):
        raise NoSePuedePublicar("Solo se puede publicar la unidad vigente.")
    if not await matricula.alumnos_de_seccion(session, seccion_id):
        raise NoSePuedePublicar("La sección no tiene alumnos.")

    momento = ahora()
    for e in de_unidad:
        e.publicada_en = momento
    await auditoria.registrar(
        session,
        usuario_id=await identidad.usuario_id_de(session, persona_id),
        accion="actualizar",
        tabla="seccion",
        registro_id=seccion_id,
        cambios={
            "publicacion": {
                "antes": None,
                "despues": {
                    "unidad": numero,
                    "evaluaciones": [e.codigo for e in de_unidad],
                },
            }
        },
    )
    await session.commit()
    session.expire_all()  # la hora se lee de la BD, igual que en el `GET`
    return await notas.registro_de_notas(session, persona_id, seccion_id)
