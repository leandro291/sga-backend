"""Publicar una unidad (RF-22): sus notas pasan a verlas los alumnos y la unidad queda
bloqueada. Solo la unidad vigente, y solo si está completa."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import ahora
from app.modules.auditoria import service as auditoria
from app.modules.evaluacion import formula, notas
from app.modules.evaluacion.models import Calificacion, Unidad
from app.modules.identidad import service as identidad
from app.modules.matricula import service as matricula
from app.modules.programacion import service as programacion


class NoSePuedePublicar(Exception):
    """La unidad no es la vigente, ya está cerrada o le faltan notas."""


def _alumnos(n: int) -> str:
    return f"{n} alumno" if n == 1 else f"{n} alumnos"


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
    cerradas = await formula.unidades_cerradas(
        session, seccion.periodo_id, evaluaciones
    )
    if numero in cerradas:
        raise NoSePuedePublicar("La unidad ya está publicada o venció.")
    if numero != formula.unidad_vigente(evaluaciones, cerradas):
        raise NoSePuedePublicar("Solo se puede publicar la unidad vigente.")
    alumnos = [
        a.detalle_id for a in await matricula.alumnos_de_seccion(session, seccion_id)
    ]
    if not alumnos:
        raise NoSePuedePublicar("La sección no tiene alumnos.")
    con_nota = Counter(
        await session.scalars(
            select(Calificacion.evaluacion_id).where(
                Calificacion.evaluacion_id.in_([e.id for e in de_unidad]),
                Calificacion.detalle_id.in_(alumnos),
            )
        )
    )
    faltan = [
        f"{e.nombre} ({_alumnos(len(alumnos) - con_nota[e.id])})"
        for e in de_unidad
        if con_nota[e.id] < len(alumnos)
    ]
    if faltan:
        raise NoSePuedePublicar(f"Faltan notas por registrar: {', '.join(faltan)}.")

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
