"""Datos ficticios: `uv run python -m app.seed` vacía la BD y la vuelve a llenar."""

import random
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import Base
from app.core.fecha import hoy

# El registro de todos los modelos: las tablas que se vacían son las de `Base`.
from app.modules.asistencia import models as _asistencia  # noqa: F401
from app.modules.auditoria import models as _auditoria  # noqa: F401
from app.modules.constancias import models as _constancias  # noqa: F401
from app.modules.estructura_academica import models as _estructura  # noqa: F401
from app.modules.evaluacion import models as _evaluacion  # noqa: F401
from app.modules.identidad import models as _identidad  # noqa: F401
from app.modules.matricula import models as _matricula  # noqa: F401
from app.modules.pagos import models as _pagos  # noqa: F401
from app.modules.planes_estudio import models as _planes  # noqa: F401
from app.modules.programacion import models as _programacion  # noqa: F401
from app.seed import (
    datos,
    estructura,
    evaluacion,
    matricula,
    pagos,
    personas,
    programacion,
)


async def sembrar(session: AsyncSession) -> dict[str, int]:
    """Vacía las 34 tablas y las llena en una sola transacción.

    Devuelve cuántas filas quedaron en cada tabla. Si algo falla, la BD queda igual.
    Con `ENTORNO=produccion` se niega sin tocar nada.
    """
    if settings.entorno == "produccion":
        raise SystemExit("ENTORNO=produccion: app.seed vacía la base y no corre aquí.")
    inicio = dict(datos.PERIODOS)[datos.PERIODO_ACTUAL]
    if not inicio <= hoy() <= inicio + timedelta(days=datos.DIAS_PERIODO):
        raise SystemExit(
            f"Hoy ({hoy()}) no cae en {datos.PERIODO_ACTUAL}: el seed no vacía nada. "
            "Fija FECHA_DEMO dentro del periodo."
        )
    tablas = ", ".join(t.name for t in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))

    rng = random.Random(datos.SEMILLA)
    est = await estructura.cargar(session)
    per = await personas.cargar(session, est, rng)
    prog = await programacion.cargar(session, est, per, rng)
    inscripciones = await matricula.cargar(session, est, per, prog, rng)
    await evaluacion.cargar(session, est, prog, inscripciones, rng)
    await pagos.cargar(session, est, per)
    await session.flush()

    conteos = {
        t.name: await session.scalar(select(func.count()).select_from(t)) or 0
        for t in Base.metadata.sorted_tables
    }
    await session.commit()
    return conteos
