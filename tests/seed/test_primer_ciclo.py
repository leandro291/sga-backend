"""`app.seed.primer_ciclo` y el recorrido del estudiante nuevo, sin red."""

import json
import time
from datetime import date
from typing import Any

import pytest
import stripe
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app
from app.modules.matricula import service as matricula
from app.modules.matricula.exceptions import SinCupo
from app.modules.matricula.models import (
    DetalleMatricula,
    Estudiante,
    Matricula,
)
from app.modules.matricula.schemas import Eleccion
from app.modules.matricula.service import Acceso
from app.modules.pagos.models import Deuda
from app.modules.programacion.models import Grupo, Seccion
from app.seed import primer_ciclo
from app.seed.datos import FORMULA_GENERAL, FRANJAS
from tests.seed.test_produccion import _uno
from tests.seed.test_produccion import sesion as _sesion
from tests.seed.test_seed import VIOLACIONES

pytestmark = pytest.mark.anyio

sesion = _sesion  # la base de producción sembrada (fixture de `test_produccion`)

INICIO = date(2027, 3, 29)  # lunes: el 2027A
DE_2027A = "(SELECT id FROM periodo WHERE codigo = '2027A')"
# Horarios de una misma sección-turno (`01S`, `02S`…) que se pisan: sus 7 secciones las
# cursa el mismo alumno.
CRUCES_DEL_TURNO = f"""
    WITH h AS (
        SELECT h.id, h.dia, h.hora_inicio, h.hora_fin, s.codigo AS turno
        FROM horario h
        LEFT JOIN grupo g ON g.id = h.grupo_id
        JOIN seccion s ON s.id = COALESCE(h.seccion_id, g.seccion_id)
        WHERE s.periodo_id = {DE_2027A}
    )
    SELECT count(*) FROM h a JOIN h b
      ON a.id < b.id AND a.turno = b.turno AND a.dia = b.dia
     AND a.hora_inicio < b.hora_fin AND b.hora_inicio < a.hora_fin
"""
CONTEOS = {
    "periodos": "SELECT count(*) FROM periodo",
    "eventos": "SELECT count(*) FROM evento_calendario",
    "secciones": "SELECT count(*) FROM seccion",
    "grupos": "SELECT count(*) FROM grupo",
    "horarios": "SELECT count(*) FROM horario",
    "unidades": "SELECT count(*) FROM unidad",
    "evaluaciones": "SELECT count(*) FROM evaluacion",
    "temas": "SELECT count(*) FROM tema_semana",
    "matriculas": "SELECT count(*) FROM matricula",
    "deudas": "SELECT count(*) FROM deuda",
}


async def _conteos(sesion: AsyncSession) -> dict[str, int]:
    return {k: await _uno(sesion, sql) for k, sql in CONTEOS.items()}


async def _sembrar(sesion: AsyncSession, turnos: int) -> int:
    creadas = await primer_ciclo.sembrar_primer_ciclo(sesion, INICIO, turnos)
    await sesion.commit()
    return creadas


async def test_primer_ciclo_siembra_7_por_turno_y_repetir_no_cambia_nada(
    sesion: AsyncSession,
):
    antes = await _conteos(sesion)
    assert await _sembrar(sesion, 2) == 14
    despues = await _conteos(sesion)
    assert despues["periodos"] == antes["periodos"] + 1
    assert despues["secciones"] == antes["secciones"] + 14
    assert despues["unidades"] == antes["unidades"] + 14 * 4
    assert despues["evaluaciones"] == antes["evaluaciones"] + 14 * len(FORMULA_GENERAL)
    assert despues["eventos"] == antes["eventos"] + 8  # el calendario del periodo
    por_periodo = f"SELECT count(*) FROM seccion WHERE periodo_id = {DE_2027A}"
    assert await _uno(sesion, por_periodo) == 14
    # 7 cursos de ciclo 1 del plan vigente más reciente, 2 secciones de cada uno.
    cursos = f"""
        SELECT count(DISTINCT c.id) FROM seccion s JOIN curso c ON c.id = s.curso_id
        WHERE s.periodo_id = {DE_2027A} AND c.ciclo = 1 AND c.plan_id = (
            SELECT id FROM plan_estudios WHERE vigente_desde = '2026A')
    """
    assert await _uno(sesion, cursos) == 7
    cupos = (
        f"SELECT array_agg(DISTINCT cupo) FROM seccion WHERE periodo_id = {DE_2027A}"
    )
    assert await _uno(sesion, cupos) == [22]
    codigos = f"""
        SELECT array_agg(DISTINCT codigo ORDER BY codigo) FROM seccion
        WHERE periodo_id = {DE_2027A}
    """
    assert await _uno(sesion, codigos) == ["01S", "02S"]
    # Los docentes son los del periodo anterior; no se cruzan docentes, aulas ni turnos.
    ajenos = f"""
        SELECT count(*) FROM seccion
        WHERE periodo_id = {DE_2027A} AND docente_id NOT IN (
            SELECT docente_id FROM seccion WHERE periodo_id <> {DE_2027A})
    """
    assert await _uno(sesion, ajenos) == 0
    for nombre in ("docente con dos clases a la vez", "aula con dos clases a la vez"):
        assert await _uno(sesion, VIOLACIONES[nombre]) == 0, nombre
    assert await _uno(sesion, CRUCES_DEL_TURNO) == 0

    # Repetir (aun con más turnos) no cambia nada: el periodo ya tiene su primer ciclo.
    assert await _sembrar(sesion, 2) == 0
    assert await _sembrar(sesion, 3) == 0
    assert await _conteos(sesion) == despues


async def test_primer_ciclo_main_dice_que_ya_esta(
    sesion: AsyncSession, capsys: pytest.CaptureFixture[str]
):
    await primer_ciclo.main(INICIO, 1)
    assert "7 secciones nuevas en 2027A" in capsys.readouterr().out
    await primer_ciclo.main(INICIO, 1)
    assert "ya está" in capsys.readouterr().out
    assert (
        await _uno(
            sesion, f"SELECT count(*) FROM seccion WHERE periodo_id = {DE_2027A}"
        )
        == 7
    )


@pytest.mark.parametrize(
    ("inicio", "turnos", "mensaje"),
    [
        (date(2027, 3, 30), 1, "no es lunes"),
        (INICIO, 0, "--turnos"),
        (date(2026, 11, 30), 1, "no es posterior a hoy"),  # hoy: 2026-12-03
        (INICIO, 9, "no cabe en el horario"),  # con 8 se agotan docentes y aulas
        (
            date(2026, 12, 7),
            1,
            "ya existe y empieza el 2026-11-30",
        ),  # otro inicio de 2026B
    ],
)
async def test_primer_ciclo_se_niega_y_no_escribe(
    sesion: AsyncSession, inicio: date, turnos: int, mensaje: str
):
    antes = await _conteos(sesion)
    with pytest.raises(SystemExit, match=mensaje):
        await primer_ciclo.sembrar_primer_ciclo(sesion, inicio, turnos)
    await sesion.rollback()
    assert await _conteos(sesion) == antes


async def test_ocupacion_del_periodo_trae_los_horarios_que_ya_hay(
    sesion: AsyncSession,
):
    """Con otras secciones en el periodo, las nuevas esquivan sus docentes y aulas."""
    filas = (
        await sesion.execute(
            text("""
                SELECT s.docente_id, h.aula_id, h.dia, h.hora_inicio
                FROM horario h
                LEFT JOIN grupo g ON g.id = h.grupo_id
                JOIN seccion s ON s.id = COALESCE(h.seccion_id, g.seccion_id)
                WHERE s.periodo_id = (SELECT id FROM periodo WHERE codigo = '2026B')
            """)
        )
    ).all()
    assert filas
    periodo = await _uno(sesion, "SELECT id FROM periodo WHERE codigo = '2026B'")
    ocupacion = await primer_ciclo._ocupacion_del_periodo(sesion, periodo)
    for docente, aula, dia, inicio in filas:
        franja = [f[0] for f in FRANJAS].index(inicio)
        assert (dia - 1, franja) in ocupacion.docente[docente]
        assert (dia - 1, franja) in ocupacion.aula[aula]


# --- El recorrido del estudiante nuevo ---

CLAIMS = {
    "sub": "user_nuevo",
    "external_id": None,
    "rol": "estudiante",
    "email": "ana.paz@unac.edu.pe",
    "email_verified": True,
    "nombres": "Ana",
    "apellidos": "Paz Rojas",
}


async def _api(metodo: str, ruta: str, **kwargs: Any) -> Response:
    app.dependency_overrides[claims_del_token] = lambda: CLAIMS
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.request(metodo, f"/api/v1{ruta}", **kwargs)
    finally:
        app.dependency_overrides.clear()


async def _aviso_de_pago(sesion_id: str) -> Response:
    cuerpo = json.dumps(
        {
            "id": "evt_1",
            "object": "event",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": sesion_id,
                    "object": "checkout.session",
                    "payment_status": "paid",
                    "payment_intent": "pi_test_recorrido",
                    "amount_total": 12000,
                    "currency": "pen",
                }
            },
        }
    )
    firma = stripe.WebhookSignature.generate_signature_header(
        cuerpo, "whsec_falso", timestamp=int(time.time())
    )
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        return await ac.post(
            "/api/v1/pagos/webhook",
            content=cuerpo,
            headers={"Stripe-Signature": firma},
        )


async def test_recorrido_con_pago(sesion: AsyncSession, claves_falsas: None):
    # Hoy (2026-12-03) cae en 2026B: entra al periodo en curso, sin sembrar otro.
    # Primer ingreso: nace con la deuda y en ciclo 1.
    assert (await _api("GET", "/yo")).status_code == 200
    deuda = (await _api("GET", "/estudiante/deuda")).json()
    assert deuda["deuda_pendiente"] is True
    assert [(d["monto_centimos"], d["periodo"]) for d in deuda["pendientes"]] == [
        (12000, "2026B")
    ]
    assert deuda["pendientes"][0]["vence_el"] == "2026-12-10"
    nuevo = await _uno(
        sesion,
        "SELECT codigo || ' ' || periodo_ingreso_id FROM estudiante "
        "ORDER BY persona_id DESC LIMIT 1",
    )
    assert nuevo.split()[0] == "2615210301"

    # Ve los 7 cursos de ciclo 1: 22 plazas menos los 10 ficticios.
    r = await _api("GET", "/matricula")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["periodo"] == "2026B" and cuerpo["deuda_pendiente"] is True
    assert len(cuerpo["cursos"]) == 7
    assert {c["ciclo"] for c in cuerpo["cursos"]} == {1}
    assert [s["libres"] for c in cuerpo["cursos"] for s in c["secciones"]] == [12] * 7

    # Arma el borrador, pero no puede completar con la deuda.
    elegidas = [
        {
            "seccion": c["secciones"][0]["id"],
            "grupo": (c["secciones"][0]["grupos"] or [{"id": None}])[0]["id"],
        }
        for c in cuerpo["cursos"]
    ]
    r = await _api("PUT", "/matricula", json={"secciones": elegidas})
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "borrador"
    r = await _api("POST", "/matricula/completar")
    assert r.status_code == 422
    assert "tienes una deuda pendiente" in r.json()["detail"]

    # Stripe avisa (simulado, firmado con un secreto falso) y la matrícula se libera.
    await sesion.execute(
        update(Deuda)
        .where(Deuda.id == deuda["pendientes"][0]["id"])
        .values(stripe_checkout_session_id="cs_test_recorrido")
    )
    await sesion.commit()
    assert (await _aviso_de_pago("cs_test_recorrido")).status_code == 200
    assert (await _api("GET", "/estudiante/deuda")).json()["deuda_pendiente"] is False
    r = await _api("POST", "/matricula/completar")
    assert r.status_code == 200, r.text
    assert (r.json()["periodo"], r.json()["estado"]) == ("2026B", "completado")
    ciclo = await _uno(sesion, "SELECT ciclo FROM matricula ORDER BY id DESC LIMIT 1")
    assert ciclo == 1
    (periodo,) = (await _api("GET", "/estudiante/cursos")).json()["periodos"]
    assert (periodo["codigo"], len(periodo["cursos"])) == ("2026B", 7)


async def test_sin_cupo(sesion: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    await _sembrar(sesion, 1)
    # Vacaciones entre 2026B y 2027A: el nuevo entra al siguiente.
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 3, 22))
    periodo_id = await _uno(sesion, f"SELECT {DE_2027A}")
    seccion = await sesion.scalar(
        select(Seccion).where(Seccion.periodo_id == periodo_id).order_by(Seccion.id)
    )
    assert seccion
    # Un turno lleno: 22 borradores (también ocupan lugar) en la primera sección.
    ficticios = (await sesion.scalars(select(Estudiante.persona_id).limit(22))).all()
    llenas = [
        Matricula(
            numero=f"52-9{i:06d}",
            estudiante_id=p,
            periodo_id=periodo_id,
            estado="borrador",
            ciclo=1,
        )
        for i, p in enumerate(ficticios)
    ]
    sesion.add_all(llenas)
    await sesion.flush()
    sesion.add_all(
        DetalleMatricula(matricula_id=m.id, seccion_id=seccion.id) for m in llenas
    )
    await sesion.commit()

    assert (await _api("GET", "/yo")).status_code == 200
    grupo = await sesion.scalar(select(Grupo.id).where(Grupo.seccion_id == seccion.id))
    nuevo = await sesion.scalar(
        select(Estudiante.persona_id).where(Estudiante.codigo == "2715210301")
    )
    assert nuevo
    with pytest.raises(SinCupo, match="Esa sección ya no tiene cupo."):
        await matricula.guardar_borrador(
            sesion,
            nuevo,
            [Eleccion(seccion=seccion.id, grupo=grupo)],
            Acceso(aprobados=frozenset(), congelada=None),
        )
