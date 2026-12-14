from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.fecha import hoy
from app.modules.estructura_academica import service as estructura
from app.modules.identidad.models import Persona
from app.modules.matricula.exceptions import SinCodigoLibre
from app.modules.matricula.models import Estudiante
from app.modules.matricula.service import _ciclo, crear_estudiante
from app.modules.pagos import service as pagos
from app.modules.pagos.models import Deuda
from app.modules.planes_estudio import service as planes
from app.modules.programacion import service as programacion

pytestmark = pytest.mark.anyio


@pytest.fixture
async def sesion(sesion_demo: AsyncSession) -> AsyncIterator[AsyncSession]:
    """El servicio solo hace `flush`: el `rollback` final deja la base como estaba."""
    yield sesion_demo
    await sesion_demo.rollback()


async def _crear(session: AsyncSession, correo: str) -> int:
    periodo = await programacion.periodo_de_matricula(session)
    assert periodo
    return await crear_estudiante(
        session,
        "Ana",
        "Paz",
        "",
        correo,
        await planes.plan_vigente_reciente(session),
        await estructura.sede_id(session),
        periodo,
    )


async def test_dos_estudiantes_reciben_301_y_302(sesion: AsyncSession):
    primero = await _crear(sesion, "a1@unac.edu.pe")
    segundo = await _crear(sesion, "a2@unac.edu.pe")
    codigos = [(await sesion.get_one(Estudiante, i)).codigo for i in (primero, segundo)]
    assert codigos == ["2715210301", "2715210302"]


async def test_sin_numeros_libres_lanza_error(sesion: AsyncSession):
    base = await sesion.get_one(Estudiante, await _crear(sesion, "a1@unac.edu.pe"))
    persona = Persona(
        nombres="X", apellido_paterno="Y", apellido_materno="Z", correo="x@unac.edu.pe"
    )
    sesion.add(persona)
    await sesion.flush()
    sesion.add(
        Estudiante(
            persona_id=persona.id,
            codigo="2715210999",
            plan_id=base.plan_id,
            sede_id=base.sede_id,
            periodo_ingreso_id=base.periodo_ingreso_id,
        )
    )
    await sesion.flush()
    with pytest.raises(SinCodigoLibre):
        await _crear(sesion, "a3@unac.edu.pe")


async def test_nace_con_deuda(sesion: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    periodo = await programacion.periodo_de_matricula(sesion)
    assert periodo and periodo.codigo == "2027A"
    persona_id = await _crear(sesion, "a1@unac.edu.pe")
    estudiante = await sesion.get_one(Estudiante, persona_id)
    assert estudiante.codigo == "2715210301"
    assert estudiante.periodo_ingreso_id == periodo.id
    assert await _ciclo(sesion, estudiante, periodo.id) == 1
    deuda = await sesion.scalar(select(Deuda).where(Deuda.persona_id == persona_id))
    assert deuda
    assert deuda.codigo_pago == "2715210301-27A-0001"
    assert (deuda.monto_centimos, deuda.moneda) == (12000, "pen")
    assert (deuda.emitida_el, deuda.vence_el) == (hoy(), periodo.plazo_fin)
    assert await pagos.tiene_deuda(sesion, persona_id)

    # El día que cierra el plazo aún vence ahí; pasado, a los 7 días.
    for correo, dias, vence in (
        ("a2@unac.edu.pe", 0, periodo.plazo_fin),
        ("a3@unac.edu.pe", 1, periodo.plazo_fin + timedelta(days=8)),
    ):
        monkeypatch.setattr(
            settings, "fecha_demo", periodo.plazo_fin + timedelta(days=dias)
        )
        otro = await _crear(sesion, correo)
        tarde = await sesion.scalar(select(Deuda).where(Deuda.persona_id == otro))
        assert tarde and (tarde.emitida_el, tarde.vence_el) == (hoy(), vence)
