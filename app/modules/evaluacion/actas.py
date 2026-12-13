"""El acta de una sección (RF-23, regla 6): existe si y solo si venció la fecha límite
de su Unidad 4. Sin planificador, se cierra de forma perezosa: al arrancar la API y
cada vez que se leen o escriben las notas de la sección."""

from datetime import datetime, time

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import LIMA
from app.modules.auditoria import service as auditoria
from app.modules.evaluacion.models import Acta, Evaluacion
from app.modules.programacion import service as programacion


async def cerrar_actas_vencidas(
    session: AsyncSession, seccion_id: int | None = None
) -> int:
    """Crea el acta de toda sección con evaluaciones cuya U4 venció y aún no la tiene (o
    solo la de `seccion_id`), con una auditoría del sistema. Idempotente; devuelve
    cuántas creó."""
    vencidas = await programacion.secciones_con_unidad_vencida(session, 4, seccion_id)
    ids = [i for i, _ in vencidas]
    if not ids:
        return 0
    con_acta = set(
        await session.scalars(select(Acta.seccion_id).where(Acta.seccion_id.in_(ids)))
    )
    con_evaluaciones = set(
        await session.scalars(
            select(Evaluacion.seccion_id)
            .where(Evaluacion.seccion_id.in_(ids))
            .distinct()
        )
    )
    cerradas = 0
    for i, limite in vencidas:
        if i in con_acta or i not in con_evaluaciones:
            continue
        cerrada_en = datetime.combine(limite, time(23, 59), LIMA)
        # Dos lecturas a la vez: la segunda no encuentra nada que crear.
        creada = await session.scalar(
            insert(Acta)
            .values(seccion_id=i, cerrada_en=cerrada_en, cerrada_por=None)
            .on_conflict_do_nothing()
            .returning(Acta.seccion_id)
        )
        if creada is None:
            continue
        await auditoria.registrar(
            session,
            usuario_id=None,
            accion="crear",
            tabla="acta",
            registro_id=i,
            cambios={"acta": {"antes": None, "despues": cerrada_en.isoformat()}},
        )
        cerradas += 1
    if cerradas:
        await session.commit()
    return cerradas


async def acta_cerrada(session: AsyncSession, seccion_id: int) -> bool:
    return (
        await session.scalar(
            select(Acta.seccion_id).where(Acta.seccion_id == seccion_id)
        )
        is not None
    )
