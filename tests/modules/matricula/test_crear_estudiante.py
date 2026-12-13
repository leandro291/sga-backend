from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.estructura_academica import service as estructura
from app.modules.identidad.models import Persona
from app.modules.matricula.exceptions import SinCodigoLibre
from app.modules.matricula.models import Estudiante
from app.modules.matricula.service import crear_estudiante
from app.modules.planes_estudio import service as planes
from app.modules.programacion import service as programacion

pytestmark = pytest.mark.anyio


@pytest.fixture
async def sesion(sesion_demo: AsyncSession) -> AsyncIterator[AsyncSession]:
    """El servicio solo hace `flush`: el `rollback` final deja la base como estaba."""
    yield sesion_demo
    await sesion_demo.rollback()


async def _crear(session: AsyncSession, correo: str) -> int:
    periodo = await programacion.periodo_actual(session)
    assert periodo
    return await crear_estudiante(
        session,
        "Ana",
        "Paz",
        "",
        correo,
        await planes.plan_vigente_reciente(session),
        await estructura.sede_id(session),
        periodo.id,
        periodo.codigo[2:4],
    )


async def test_dos_estudiantes_reciben_301_y_302(sesion: AsyncSession):
    primero = await _crear(sesion, "a1@unac.edu.pe")
    segundo = await _crear(sesion, "a2@unac.edu.pe")
    codigos = [(await sesion.get_one(Estudiante, i)).codigo for i in (primero, segundo)]
    assert codigos == ["2615210301", "2615210302"]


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
            codigo="2615210999",
            plan_id=base.plan_id,
            sede_id=base.sede_id,
            periodo_ingreso_id=base.periodo_ingreso_id,
        )
    )
    await sesion.flush()
    with pytest.raises(SinCodigoLibre):
        await _crear(sesion, "a3@unac.edu.pe")
