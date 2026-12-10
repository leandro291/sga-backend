from datetime import date

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.identidad.models import Persona
from app.modules.programacion.service import inicio_docente
from app.seed.clerk import personas_demo

pytestmark = pytest.mark.anyio


async def _villanueva(session: AsyncSession) -> Persona:
    return (await personas_demo(session))["docente"]


async def test_secciones_del_docente_con_los_dias_de_sus_grupos(
    sesion_demo: AsyncSession,
):
    inicio = await inicio_docente(sesion_demo, (await _villanueva(sesion_demo)).id)
    assert [(s.curso_nombre, s.seccion, s.dias) for s in inicio.secciones] == [
        ("Física II", "03S", [5]),
        ("Sistemas Digitales", "01S", [2, 3]),
        ("Sistemas Digitales", "02S", [4]),
    ]


async def test_calendario_del_periodo_con_su_estado(sesion_demo: AsyncSession):
    inicio = await inicio_docente(sesion_demo, (await _villanueva(sesion_demo)).id)
    estados = [e.estado for e in inicio.calendario]
    assert (len(estados), estados.count("pasado")) == (8, 5)
    por_nombre = {e.nombre: e.estado for e in inicio.calendario}
    assert por_nombre["Clases"] == "en_curso"
    assert por_nombre["Fin del registro de la Unidad 4"] == "proximo"


async def test_vacaciones_sin_periodo(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 10))
    inicio = await inicio_docente(sesion_demo, (await _villanueva(sesion_demo)).id)
    assert inicio.periodo is None
    assert (inicio.secciones, inicio.clases, inicio.calendario) == ([], [], [])
