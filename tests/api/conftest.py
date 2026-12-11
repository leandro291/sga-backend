"""La escena de las pruebas de material: el docente, el estudiante y dos secciones."""

from collections.abc import AsyncIterator
from typing import NamedTuple

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.models import Acta, Calificacion, Evaluacion
from app.modules.identidad.service import enlazar_usuario
from app.modules.programacion.models import Material, Periodo, Seccion
from app.seed.clerk import organizacion_raiz, personas_demo

_SUBIDOS = Material.tipo.in_(("silabo", "archivo"))


class Escena(NamedTuple):
    suya: int
    ajena: int
    docente: dict[str, str]
    estudiante: dict[str, str]


@pytest.fixture
async def escena(sesion_demo: AsyncSession) -> AsyncIterator[Escena]:
    """Villanueva (docente) y Alejandra enlazados; una sección suya y una ajena."""
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    villanueva, alejandra = personas["docente"], personas["estudiante"]
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await sesion_demo.execute(delete(Material).where(_SUBIDOS))
    await sesion_demo.commit()
    ultimo = await sesion_demo.scalar(select(func.coalesce(func.max(Material.id), 0)))
    primera = select(func.min(Seccion.id))
    suya = await sesion_demo.scalar(primera.where(Seccion.docente_id == villanueva.id))
    ajena = await sesion_demo.scalar(primera.where(Seccion.docente_id != villanueva.id))
    assert suya and ajena
    yield Escena(
        suya,
        ajena,
        {"sub": "user_d", "external_id": str(villanueva.id)},
        {"sub": "user_a", "external_id": str(alejandra.id)},
    )
    await sesion_demo.execute(delete(Material).where(Material.id > (ultimo or 0)))
    await sesion_demo.commit()


@pytest.fixture
async def seccion(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
) -> AsyncIterator[int]:
    """El `id` de ISEE504 02S; al terminar, deja sus notas, publicaciones y actas como
    en el seed (U1 a U3 publicadas, U4 abierta) y borra la auditoría de las pruebas."""
    i = secciones_2026b["ISEE504", "02S"]
    ids = select(Evaluacion.id).where(Evaluacion.seccion_id == i)
    publicadas = (
        await sesion_demo.execute(
            select(Evaluacion.id, Evaluacion.publicada_en).where(
                Evaluacion.seccion_id == i
            )
        )
    ).all()
    notas = (
        await sesion_demo.execute(
            select(
                Calificacion.evaluacion_id, Calificacion.detalle_id, Calificacion.nota
            ).where(Calificacion.evaluacion_id.in_(ids))
        )
    ).all()
    yield i
    await sesion_demo.rollback()
    for evaluacion_id, publicada_en in publicadas:
        await sesion_demo.execute(
            update(Evaluacion)
            .where(Evaluacion.id == evaluacion_id)
            .values(publicada_en=publicada_en)
        )
    await sesion_demo.execute(
        delete(Calificacion).where(Calificacion.evaluacion_id.in_(ids))
    )
    sesion_demo.add_all(
        Calificacion(evaluacion_id=e, detalle_id=d, nota=n) for e, d, n in notas
    )
    # El seed no cierra actas de 2026B (su U4 vence el 18-12): todas son de las pruebas.
    periodo = select(Periodo.id).where(Periodo.codigo == "2026B")
    await sesion_demo.execute(
        delete(Acta).where(
            Acta.seccion_id.in_(
                select(Seccion.id).where(Seccion.periodo_id.in_(periodo))
            )
        )
    )
    await sesion_demo.execute(
        delete(Auditoria).where(Auditoria.tabla.in_(("seccion", "acta")))
    )
    await sesion_demo.commit()
