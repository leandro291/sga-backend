from collections.abc import AsyncIterator
from datetime import date, datetime, time
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import LIMA
from app.main import app
from app.modules.asistencia import estudiante
from app.modules.asistencia.models import Asistencia
from app.modules.matricula.service import alumnos_de_seccion
from app.modules.programacion.models import Grupo, Horario

pytestmark = pytest.mark.anyio

AHORA = datetime(2026, 12, 3, 10, 15, tzinfo=LIMA)
ALEJANDRA = "2415210318"


@pytest.fixture(autouse=True)
def reloj(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jueves 3 de diciembre, 10:15: la práctica de la 02S está en curso."""
    monkeypatch.setattr(estudiante, "ahora", lambda: AHORA)


async def _asistencia(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/asistencia")
    finally:
        app.dependency_overrides.clear()


async def _seccion(cuentas: Any, curso: str) -> dict[str, Any]:
    r = await _asistencia(cuentas[0])
    assert r.status_code == 200
    (seccion,) = (s for s in r.json()["secciones"] if s["curso_codigo"] == curso)
    return seccion


def _totales(seccion: dict[str, Any]) -> tuple[int, int, int, int]:
    t = seccion["totales"]
    return t["A"], t["T"], t["F"], t["J"]


async def test_sus_cinco_cursos_con_totales_y_porcentaje(cuentas: Any):
    r = await _asistencia(cuentas[0])
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["periodo"] == {
        "codigo": "2026B",
        "inicio": "2026-08-31",
        "fin": "2026-12-19",
    }
    assert cuerpo["semana_actual"] == 14
    codigos = [s["curso_codigo"] for s in cuerpo["secciones"]]
    assert codigos == sorted(codigos) and len(codigos) == 5
    digitales = next(s for s in cuerpo["secciones"] if s["curso_codigo"] == "ISEE504")
    assert digitales["seccion"] == "02S"
    assert _totales(digitales) == (25, 0, 2, 0)
    assert (digitales["programadas"], digitales["porcentaje"]) == (32, 94)
    assert digitales["inhabilitado"] is False
    otra = next(s for s in cuerpo["secciones"] if s["curso_codigo"] == "ISEE502")
    assert (otra["seccion"], _totales(otra)) == ("01S", (24, 1, 2, 1))
    assert (otra["programadas"], otra["porcentaje"]) == (32, 94)


async def test_cada_bloque_trae_16_semanas_y_la_clase_de_ahora(cuentas: Any):
    digitales = await _seccion(cuentas, "ISEE504")
    teoria, practica = digitales["bloques"]
    assert [teoria["tipo"], practica["tipo"]] == ["T", "P"]
    assert all(len(b["semanas"]) == 16 for b in digitales["bloques"])
    assert practica["semanas"][0]["fecha"] == "2026-09-03"
    s14 = practica["semanas"][13]
    assert (s14["fecha"], s14["marca"], s14["ahora"]) == ("2026-12-03", None, True)
    assert teoria["semanas"][13]["marca"] == "A"  # ya pasó: tiene marca
    assert not teoria["semanas"][13]["ahora"]
    assert [s["marca"] for s in practica["semanas"][4:5]] == ["F"]
    assert practica["semanas"][15]["marca"] is None  # futura


async def test_la_practica_trae_solo_el_bloque_de_su_grupo(
    cuentas: Any, sesion_demo: AsyncSession
):
    antes = await _seccion(cuentas, "ISEE502")
    assert [(b["tipo"], b["grupo"]) for b in antes["bloques"]] == [
        ("T", None),
        ("P", "02P"),
    ]
    ajeno = Grupo(seccion_id=antes["id"], codigo="99P", cupo=5)
    sesion_demo.add(ajeno)
    await sesion_demo.flush()
    aula = await sesion_demo.scalar(select(Horario.aula_id).limit(1))
    assert aula
    sesion_demo.add(
        Horario(
            grupo_id=ajeno.id,
            tipo="P",
            dia=2,
            hora_inicio=time(8),
            hora_fin=time(10),
            aula_id=aula,
        )
    )
    await sesion_demo.commit()
    try:
        despues = await _seccion(cuentas, "ISEE502")
    finally:
        await sesion_demo.execute(delete(Horario).where(Horario.grupo_id == ajeno.id))
        await sesion_demo.execute(delete(Grupo).where(Grupo.id == ajeno.id))
        await sesion_demo.commit()
    assert despues["bloques"] == antes["bloques"]  # sin el 99P
    assert despues["programadas"] == 32


@pytest.mark.parametrize(
    ("hora", "teoria", "practica"),
    [
        (time(7, 59), False, False),
        (time(8, 0), True, False),  # el inicio cuenta
        (
            time(9, 40),
            False,
            True,
        ),  # el fin de la teoría no; el inicio de la práctica sí
        (time(13, 0), False, False),  # el fin de la práctica no
    ],
)
async def test_ahora_incluye_el_inicio_y_excluye_el_fin(
    cuentas: Any,
    monkeypatch: pytest.MonkeyPatch,
    hora: time,
    teoria: bool,
    practica: bool,
):
    monkeypatch.setattr(
        estudiante, "ahora", lambda: datetime.combine(AHORA.date(), hora, LIMA)
    )
    bloques = (await _seccion(cuentas, "ISEE504"))["bloques"]
    assert [b["semanas"][13]["ahora"] for b in bloques] == [teoria, practica]


async def test_semana_16_es_la_actual_el_lunes_de_la_ultima_semana(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 14))
    r = await _asistencia(cuentas[0])
    assert r.json()["semana_actual"] == 16


@pytest.fixture
async def marcas_intactas(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
) -> AsyncIterator[dict[str, int]]:
    """Da los `id` de horario (`T`, `P`) de ISEE504 02S; al terminar, devuelve a
    Alejandra sus marcas del seed."""
    seccion = secciones_2026b["ISEE504", "02S"]
    detalle = next(
        a.detalle_id
        for a in await alumnos_de_seccion(sesion_demo, seccion)
        if a.codigo == ALEJANDRA
    )
    suyas = Asistencia.detalle_id == detalle
    antes = (await sesion_demo.execute(select(Asistencia).where(suyas))).scalars().all()
    copia = [(a.horario_id, a.semana, a.estado) for a in antes]
    horarios = {
        tipo: i
        for tipo, i in await sesion_demo.execute(
            select(Horario.tipo, Horario.id).where(Horario.seccion_id == seccion)
        )
    }
    yield {**horarios, "detalle": detalle}
    await sesion_demo.rollback()
    for h, s, e in copia:
        await sesion_demo.execute(
            update(Asistencia)
            .where(suyas, Asistencia.horario_id == h, Asistencia.semana == s)
            .values(estado=e)
        )
    await sesion_demo.commit()


async def _marcar(
    sesion: AsyncSession, ids: dict[str, int], tipo: str, semana: int, estado: str
):
    await sesion.execute(
        update(Asistencia)
        .where(
            Asistencia.detalle_id == ids["detalle"],
            Asistencia.horario_id == ids[tipo],
            Asistencia.semana == semana,
        )
        .values(estado=estado)
    )
    await sesion.commit()


async def test_inhabilitado_con_10_faltas_de_32_y_no_con_9(
    cuentas: Any, sesion_demo: AsyncSession, marcas_intactas: dict[str, int]
):
    ids = marcas_intactas
    for semana in (1, 2, 3, 4, 6, 7, 8):  # 2 del seed + 7 = 9 de 32
        await _marcar(sesion_demo, ids, "T", semana, "F")
    nueve = await _seccion(cuentas, "ISEE504")
    assert (_totales(nueve)[2], nueve["inhabilitado"]) == (9, False)  # 28,1 %
    await _marcar(sesion_demo, ids, "P", 6, "F")
    diez = await _seccion(cuentas, "ISEE504")
    assert (_totales(diez)[2], diez["inhabilitado"]) == (10, True)  # 31,25 %
    assert diez["porcentaje"] == 69  # 100 · 22/32 = 68,75


async def test_justificada_y_tardanza_no_suman_a_faltas(
    cuentas: Any, sesion_demo: AsyncSession, marcas_intactas: dict[str, int]
):
    ids = marcas_intactas
    for semana in (1, 2, 3, 4, 6, 7, 8):
        await _marcar(sesion_demo, ids, "T", semana, "F")  # 9 faltas
    await _marcar(sesion_demo, ids, "P", 3, "J")
    await _marcar(sesion_demo, ids, "P", 4, "T")
    seccion = await _seccion(cuentas, "ISEE504")
    assert _totales(seccion) == (16, 1, 9, 1)  # 25 A del seed menos 9 cambiadas
    assert seccion["inhabilitado"] is False


async def test_matricula_en_borrador_no_ve_cursos(cuentas: Any, en_borrador: None):
    cuerpo = (await _asistencia(cuentas[0])).json()
    assert cuerpo["periodo"]["codigo"] == "2026B"
    assert cuerpo["secciones"] == []


async def test_sin_periodo_en_curso_responde_vacio(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 15))
    r = await _asistencia(cuentas[0])
    assert r.status_code == 200
    assert r.json() == {"periodo": None, "semana_actual": None, "secciones": []}


async def test_docente_responde_403_y_sin_token_401(cuentas: Any):
    assert (await _asistencia(cuentas[1])).status_code == 403
    assert (await _asistencia(None)).status_code == 401
