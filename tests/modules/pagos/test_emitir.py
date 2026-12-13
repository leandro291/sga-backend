from collections.abc import AsyncIterator
from datetime import date

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.fecha import hoy
from app.modules.identidad import service as identidad
from app.modules.pagos import service as pagos
from app.modules.pagos.exceptions import SinConceptoDeMatricula
from app.modules.pagos.models import ConceptoPago, Deuda
from app.modules.programacion import service as programacion

pytestmark = pytest.mark.anyio

VENCE = date(2027, 3, 26)


@pytest.fixture
async def sesion(sesion_demo: AsyncSession) -> AsyncIterator[AsyncSession]:
    """El servicio solo hace `flush`: el `rollback` final deja la base como estaba."""
    yield sesion_demo
    await sesion_demo.rollback()


async def _deudas(session: AsyncSession, codigo: str) -> list[Deuda]:
    consulta = select(Deuda).where(Deuda.codigo_pago.like(f"{codigo}-%"))
    return list(await session.scalars(consulta))


async def test_emite_una_vez(sesion: AsyncSession):
    persona = await identidad.crear_persona(sesion, "Ana", "Paz", "", "a@unac.edu.pe")
    periodo = await programacion.periodo_de_matricula(sesion)
    assert periodo and periodo.codigo == "2027A"
    # El precio sale del concepto en la base, no de quien llama.
    await sesion.execute(
        update(ConceptoPago)
        .where(ConceptoPago.nombre == pagos.DERECHO_DE_MATRICULA)
        .values(monto_centimos=12345)
    )

    for _ in range(2):
        await pagos.emitir_derecho_de_matricula(
            sesion, persona.id, "2715210301", periodo, VENCE
        )
    (deuda,) = await _deudas(sesion, "2715210301")
    assert deuda.codigo_pago == "2715210301-27A-0001"
    assert (deuda.persona_id, deuda.periodo_id) == (persona.id, periodo.id)
    assert (deuda.monto_centimos, deuda.moneda) == (12345, "pen")
    assert (deuda.emitida_el, deuda.vence_el) == (hoy(), VENCE)
    assert await pagos.tiene_deuda(sesion, persona.id)


async def test_sin_concepto_lanza_error_y_no_deja_deuda(sesion: AsyncSession):
    persona = await identidad.crear_persona(sesion, "Ana", "Paz", "", "a@unac.edu.pe")
    periodo = await programacion.periodo_de_matricula(sesion)
    assert periodo
    await sesion.execute(
        update(ConceptoPago)
        .where(ConceptoPago.nombre == pagos.DERECHO_DE_MATRICULA)
        .values(nombre="Otro")
    )
    with pytest.raises(SinConceptoDeMatricula):
        await pagos.emitir_derecho_de_matricula(
            sesion, persona.id, "2715210301", periodo, VENCE
        )
    assert await _deudas(sesion, "2715210301") == []


async def test_codigo_de_otra_persona_falla_y_no_deja_deuda(sesion: AsyncSession):
    ana = await identidad.crear_persona(sesion, "Ana", "Paz", "", "a@unac.edu.pe")
    eva = await identidad.crear_persona(sesion, "Eva", "Gil", "", "e@unac.edu.pe")
    periodo = await programacion.periodo_de_matricula(sesion)
    assert periodo
    await pagos.emitir_derecho_de_matricula(
        sesion, ana.id, "2715210301", periodo, VENCE
    )
    # Mismo código, otra persona: no pasa en silencio (nacería sin deuda).
    with pytest.raises(IntegrityError):
        await pagos.emitir_derecho_de_matricula(
            sesion, eva.id, "2715210301", periodo, VENCE
        )
