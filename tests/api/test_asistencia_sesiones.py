from collections import Counter
from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.fecha import LIMA
from app.main import app
from app.modules.asistencia import sesiones
from app.modules.asistencia.models import Asistencia
from app.modules.matricula.models import DetalleMatriculaGrupo
from app.modules.matricula.service import alumnos_de_seccion
from app.modules.programacion.models import Grupo, Horario, Seccion

pytestmark = pytest.mark.anyio

AHORA = datetime(2026, 12, 3, 10, 15, tzinfo=LIMA)
ALEJANDRA = "2415210318"


@pytest.fixture(autouse=True)
def reloj(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jueves 3 de diciembre, 10:15: la teoría de la 02S ya pasó y su práctica va."""
    monkeypatch.setattr(sesiones, "ahora", lambda: AHORA)


async def _pedir(
    claims: dict[str, str] | None,
    ruta: str,
    marcas: list[dict[str, Any]] | None = None,
) -> Response:
    """`GET` de `/secciones/…`; con `marcas`, `PUT`."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if marcas is None:
                return await ac.get(f"/api/v1/secciones/{ruta}")
            return await ac.put(f"/api/v1/secciones/{ruta}", json={"marcas": marcas})
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
async def bloques(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
) -> dict[str, int]:
    """Los `id` de horario de la teoría y la práctica de ISEE504 02S."""
    filas = await sesion_demo.execute(
        select(Horario.tipo, Horario.id).where(
            Horario.seccion_id == secciones_2026b["ISEE504", "02S"]
        )
    )
    return {tipo: i for tipo, i in filas}


@pytest.fixture
async def seccion(secciones_2026b: dict[tuple[str, str], int]) -> int:
    return secciones_2026b["ISEE504", "02S"]


@pytest.fixture
async def asistencia_intacta(
    sesion_demo: AsyncSession, bloques: dict[str, int]
) -> AsyncIterator[None]:
    """Al terminar, deja la asistencia de la 02S como en el seed."""
    ids = list(bloques.values())
    antes = (
        await sesion_demo.execute(
            select(
                Asistencia.horario_id,
                Asistencia.semana,
                Asistencia.detalle_id,
                Asistencia.estado,
                Asistencia.registrada_en,
            ).where(Asistencia.horario_id.in_(ids))
        )
    ).all()
    yield
    await sesion_demo.rollback()
    await sesion_demo.execute(delete(Asistencia).where(Asistencia.horario_id.in_(ids)))
    sesion_demo.add_all(
        Asistencia(
            horario_id=h, semana=s, detalle_id=d, estado=e, registrada_en=registrada
        )
        for h, s, d, e, registrada in antes
    )
    await sesion_demo.commit()


def _marcas(cuerpo: dict[str, Any], estado: str = "A") -> list[dict[str, Any]]:
    return [
        {"detalle_id": a["detalle_id"], "estado": estado} for a in cuerpo["alumnos"]
    ]


async def _filas(sesion_demo: AsyncSession, horario: int, semana: int):
    """`{detalle_id: (estado, registrada_en)}` de una sesión, leída de la BD."""
    sesion_demo.expire_all()
    filas = await sesion_demo.execute(
        select(
            Asistencia.detalle_id, Asistencia.estado, Asistencia.registrada_en
        ).where(Asistencia.horario_id == horario, Asistencia.semana == semana)
    )
    return {d: (e, r) for d, e, r in filas}


async def test_sesiones_de_la_seccion_con_su_estado(
    cuentas: Any, seccion: int, bloques: dict[str, int]
):
    r = await _pedir(cuentas[1], f"{seccion}/sesiones")
    assert r.status_code == 200
    sesiones_ = r.json()["sesiones"]
    assert len(sesiones_) == 32
    # Por semana, día y hora de inicio: teoría (8:00) y luego práctica (9:40).
    assert [(s["semana"], s["tipo"]) for s in sesiones_[:4]] == [
        (1, "T"),
        (1, "P"),
        (2, "T"),
        (2, "P"),
    ]
    assert sesiones_[0] == {
        "horario_id": bloques["T"],
        "semana": 1,
        "tipo": "T",
        "grupo": None,
        "fecha": "2026-09-03",
        "inicio": "08:00:00",
        "fin": "09:40:00",
        "aula": "Aula 302",
        "estado": "registrada",
        "ahora": False,
    }
    estados = {(s["semana"], s["tipo"]): (s["estado"], s["ahora"]) for s in sesiones_}
    assert estados[14, "T"] == ("registrada", False)
    assert estados[14, "P"] == ("pendiente", True)  # empezó a las 9:40, sin marcas
    assert estados[15, "T"] == estados[16, "P"] == ("programada", False)
    assert Counter(s["estado"] for s in sesiones_) == {
        "registrada": 27,
        "pendiente": 1,
        "programada": 4,
    }


@pytest.mark.usefixtures("asistencia_intacta")
async def test_bordes_exactos_del_fin_y_del_inicio_de_una_clase(
    cuentas: Any,
    monkeypatch: pytest.MonkeyPatch,
    seccion: int,
    bloques: dict[str, int],
):
    """A las 9:40 en punto termina la teoría y empieza la práctica."""
    monkeypatch.setattr(sesiones, "ahora", lambda: AHORA.replace(hour=9, minute=40))
    lista = (await _pedir(cuentas[1], f"{seccion}/sesiones")).json()["sesiones"]
    estados = {(s["semana"], s["tipo"]): (s["estado"], s["ahora"]) for s in lista}
    assert estados[14, "T"] == ("registrada", False)
    assert estados[14, "P"] == ("pendiente", True)
    ruta = f"{seccion}/sesiones/{bloques['P']}/14"
    marcas = _marcas((await _pedir(cuentas[1], ruta)).json())
    assert (await _pedir(cuentas[1], ruta, marcas)).status_code == 200


async def test_sesiones_solo_para_el_docente_de_la_seccion(
    cuentas: Any, sesion_demo: AsyncSession, seccion: int
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != int(cuentas[1]["external_id"]))
    )
    for ruta, claims, estado in (
        (f"{ajena}/sesiones", cuentas[1], 403),
        ("999999/sesiones", cuentas[1], 403),
        (f"{seccion}/sesiones", cuentas[0], 403),  # estudiante
        (f"{seccion}/sesiones", None, 401),
    ):
        assert (await _pedir(claims, ruta)).status_code == estado


async def test_sesion_de_teoria_trae_a_los_22_alumnos_con_su_marca_y_sus_faltas(
    cuentas: Any, sesion_demo: AsyncSession, seccion: int, bloques: dict[str, int]
):
    r = await _pedir(cuentas[1], f"{seccion}/sesiones/{bloques['T']}/5")
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["estado"], cuerpo["marcados"], len(cuerpo["alumnos"])) == (
        "registrada",
        22,
        22,
    )
    assert cuerpo["registrada_en"] is not None
    esperado = [a.codigo for a in await alumnos_de_seccion(sesion_demo, seccion)]
    assert [a["codigo"] for a in cuerpo["alumnos"]] == esperado  # por apellidos
    alejandra = next(a for a in cuerpo["alumnos"] if a["codigo"] == ALEJANDRA)
    assert alejandra == {
        "detalle_id": alejandra["detalle_id"],
        "codigo": ALEJANDRA,
        "nombre": "Quispe Huamán, Alejandra",
        "estado": "F",  # semana 5
        "faltas": 2,
        "programadas": 32,
        "inhabilitado": False,
    }


async def test_sesion_pendiente_trae_a_los_alumnos_sin_marca(
    cuentas: Any, seccion: int, bloques: dict[str, int]
):
    r = await _pedir(cuentas[1], f"{seccion}/sesiones/{bloques['P']}/14")
    cuerpo = r.json()
    assert (cuerpo["estado"], cuerpo["ahora"], cuerpo["marcados"]) == (
        "pendiente",
        True,
        0,
    )
    assert cuerpo["registrada_en"] is None
    assert {a["estado"] for a in cuerpo["alumnos"]} == {None}
    assert len(cuerpo["alumnos"]) == 22


async def test_sesion_de_laboratorio_trae_solo_a_los_alumnos_del_grupo(
    cuentas: Any,
    sesion_demo: AsyncSession,
    secciones_2026b: dict[tuple[str, str], int],
):
    seccion = secciones_2026b["ISEE302", "03S"]
    filas = await sesion_demo.execute(
        select(Horario.tipo, Horario.id)
        .outerjoin(Grupo, Grupo.id == Horario.grupo_id)
        .where(func.coalesce(Horario.seccion_id, Grupo.seccion_id) == seccion)
    )
    horarios = {tipo: i for tipo, i in filas}
    teoria, laboratorio = horarios["T"], horarios["L"]
    todos = (await _pedir(cuentas[1], f"{seccion}/sesiones/{teoria}/1")).json()
    assert len(todos["alumnos"]) == 14
    # Un alumno sin grupo sigue en la teoría, pero no está en el laboratorio.
    sacado = todos["alumnos"][0]["detalle_id"]
    quitada = (
        await sesion_demo.execute(
            select(DetalleMatriculaGrupo).where(
                DetalleMatriculaGrupo.detalle_id == sacado
            )
        )
    ).scalar_one()
    grupo = quitada.grupo_id
    await sesion_demo.delete(quitada)
    await sesion_demo.commit()
    try:
        sesion_t = (await _pedir(cuentas[1], f"{seccion}/sesiones/{teoria}/1")).json()
        sesion_l = (
            await _pedir(cuentas[1], f"{seccion}/sesiones/{laboratorio}/1")
        ).json()
    finally:
        sesion_demo.add(DetalleMatriculaGrupo(detalle_id=sacado, grupo_id=grupo))
        await sesion_demo.commit()
    assert len(sesion_t["alumnos"]) == 14
    assert len(sesion_l["alumnos"]) == 13
    # Su marca sigue en la BD, pero ya no cuenta: no es de la sesión.
    assert (sesion_t["marcados"], sesion_l["marcados"]) == (14, 13)
    assert sacado not in {a["detalle_id"] for a in sesion_l["alumnos"]}
    assert (sesion_l["tipo"], sesion_l["grupo"]) == ("L", "90G")


async def test_sesion_de_otra_seccion_o_con_datos_fuera_de_rango(
    cuentas: Any, sesion_demo: AsyncSession, seccion: int, bloques: dict[str, int]
):
    ajeno = await sesion_demo.scalar(
        select(Horario.id).where(Horario.seccion_id != seccion).limit(1)
    )
    for ruta in (
        f"{seccion}/sesiones/{ajeno}/1",  # horario de otra sección
        f"{seccion}/sesiones/999999/1",
    ):
        r = await _pedir(cuentas[1], ruta)
        assert (r.status_code, r.json()) == (
            403,
            {"detail": "No tienes permiso para entrar aquí."},
        )
        assert (await _pedir(cuentas[1], ruta, [])).status_code == 403
    for ruta in (
        f"{seccion}/sesiones/{bloques['T']}/0",
        f"{seccion}/sesiones/{bloques['T']}/17",
        f"{seccion}/sesiones/0/1",
    ):
        assert (await _pedir(cuentas[1], ruta)).status_code == 422
    assert (
        await _pedir(cuentas[0], f"{seccion}/sesiones/{bloques['T']}/1")
    ).status_code == 403


@pytest.mark.usefixtures("asistencia_intacta")
async def test_guardar_una_sesion_pendiente_y_corregir_una_marca(
    cuentas: Any,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    seccion: int,
    bloques: dict[str, int],
):
    ruta = f"{seccion}/sesiones/{bloques['P']}/14"
    marcas = _marcas((await _pedir(cuentas[1], ruta)).json())
    r = await _pedir(cuentas[1], ruta, marcas)
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["estado"], cuerpo["marcados"]) == ("registrada", 22)
    assert datetime.fromisoformat(cuerpo["registrada_en"]) == AHORA
    assert {a["estado"] for a in cuerpo["alumnos"]} == {"A"}

    # Corregir: solo cambia la fila de ese alumno, y solo su `registrada_en`.
    despues = AHORA + timedelta(minutes=5)
    monkeypatch.setattr(sesiones, "ahora", lambda: despues)
    marcas[0]["estado"] = "F"
    r = await _pedir(cuentas[1], ruta, marcas)
    assert r.status_code == 200
    assert r.json()["alumnos"][0]["estado"] == "F"
    assert r.json()["alumnos"][0]["faltas"] == 1
    filas = await _filas(sesion_demo, bloques["P"], 14)
    cambiada = marcas[0]["detalle_id"]
    assert filas[cambiada] == ("F", despues)
    assert {r_ for d, (_, r_) in filas.items() if d != cambiada} == {AHORA}


@pytest.mark.usefixtures("asistencia_intacta")
async def test_una_marca_invalida_no_guarda_nada(
    cuentas: Any, sesion_demo: AsyncSession, seccion: int, bloques: dict[str, int]
):
    ruta = f"{seccion}/sesiones/{bloques['P']}/14"
    completas = _marcas((await _pedir(cuentas[1], ruta)).json())
    for marcas, texto in (
        ([], "Marca a todos los alumnos de la sesión."),
        (completas[1:], "Marca a todos los alumnos de la sesión."),
        (completas + [completas[0]], "Hay un alumno repetido."),
        (
            completas[1:] + [{"detalle_id": 999_999, "estado": "A"}],
            "Hay un alumno que no es de esta sesión.",
        ),
    ):
        r = await _pedir(cuentas[1], ruta, marcas)
        assert (r.status_code, r.json()) == (422, {"detail": texto})
    assert (
        await _pedir(
            cuentas[1], ruta, [{**completas[0], "estado": "X"}, *completas[1:]]
        )
    ).status_code == 422
    assert await _filas(sesion_demo, bloques["P"], 14) == {}


@pytest.mark.usefixtures("asistencia_intacta")
async def test_no_se_guarda_una_sesion_que_no_empieza_ni_fuera_del_periodo(
    cuentas: Any,
    monkeypatch: pytest.MonkeyPatch,
    sesion_demo: AsyncSession,
    seccion: int,
    bloques: dict[str, int],
):
    futura = f"{seccion}/sesiones/{bloques['P']}/15"
    marcas = _marcas((await _pedir(cuentas[1], futura)).json())
    r = await _pedir(cuentas[1], futura, marcas)
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Esta sesión todavía no empieza."},
    )
    assert await _filas(sesion_demo, bloques["P"], 15) == {}
    # La del periodo en curso se guarda; con el periodo ya cerrado, no.
    monkeypatch.setattr(sesiones, "ahora", lambda: AHORA + timedelta(days=30))
    r = await _pedir(cuentas[1], f"{seccion}/sesiones/{bloques['P']}/14", marcas)
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "Solo se modifica la asistencia del periodo en curso."},
    )


async def test_solo_el_docente_de_la_seccion_guarda(
    cuentas: Any, sesion_demo: AsyncSession, seccion: int, bloques: dict[str, int]
):
    ruta = f"{seccion}/sesiones/{bloques['P']}/14"
    marcas = [{"detalle_id": 1, "estado": "A"}]
    assert (await _pedir(cuentas[0], ruta, marcas)).status_code == 403
    assert (await _pedir(None, ruta, marcas)).status_code == 401
    assert await _filas(sesion_demo, bloques["P"], 14) == {}
