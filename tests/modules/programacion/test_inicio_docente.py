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


async def test_secciones_del_docente_con_sus_bloques_y_aulas(
    sesion_demo: AsyncSession,
):
    inicio = await inicio_docente(sesion_demo, (await _villanueva(sesion_demo)).id)
    por_seccion = {
        (s.curso_codigo, s.curso_nombre, s.seccion): [
            (
                b.tipo,
                b.dia,
                b.inicio.isoformat("minutes"),
                b.fin.isoformat("minutes"),
                b.aula,
            )
            for b in s.bloques
        ]
        for s in inicio.secciones
    }
    assert list(por_seccion) == [
        ("ISEE302", "Física II", "03S"),
        ("ISEE504", "Sistemas Digitales", "01S"),
        ("ISEE504", "Sistemas Digitales", "02S"),
    ]
    assert por_seccion[("ISEE504", "Sistemas Digitales", "02S")] == [
        ("T", 4, "08:00", "09:40", "Aula 302"),
        ("P", 4, "09:40", "13:00", "Aula 302"),
    ]
    # El laboratorio cuelga del grupo de la sección y aun así sale en sus bloques.
    assert [b[:2] for b in por_seccion[("ISEE302", "Física II", "03S")]] == [
        ("T", 5),
        ("L", 5),
    ]


async def test_persona_sin_secciones_en_el_periodo(sesion_demo: AsyncSession):
    # El seed no tiene docentes libres en 2026B: Alejandra no dicta ninguna sección.
    alejandra = (await personas_demo(sesion_demo))["estudiante"]
    inicio = await inicio_docente(sesion_demo, alejandra.id)
    assert inicio.periodo == "2026B"
    assert (inicio.secciones, inicio.clases) == ([], [])
    assert len(inicio.calendario) == 8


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
