from datetime import date, datetime, timedelta
from io import BytesIO
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import LIMA
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.models import Acta, Calificacion, Evaluacion
from app.modules.programacion.models import Seccion

pytestmark = pytest.mark.anyio

# ISEE504 02S en el seed: U1 a U3 vencidas, U4 abierta y a medias.
ALVARADO = "2415210302"  # 12, 14, 13 y 15
CASTILLO = "2315210411"  # 9, 10, 8 y sin U4
BENDEZU = "2415210305"  # 16, 15, 17 y 18
RANGO = "La nota debe ser de 0 a 20, con hasta 2 decimales."
CERRADA = "Solo se editan las notas de la unidad vigente."
_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _pedir(
    claims: dict[str, str] | None,
    seccion_id: int,
    notas: list[dict[str, Any]] | None = None,
    *,
    excel: bool = False,
) -> Response:
    """`GET` de las notas o, si se dan celdas, `PUT`; con `excel`, el `.xlsx`."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    ruta = f"/api/v1/secciones/{seccion_id}/notas" + ("/excel" if excel else "")
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if notas is None:
                return await ac.get(ruta)
            return await ac.put(ruta, json={"notas": notas})
    finally:
        app.dependency_overrides.clear()


def _alumno(cuerpo: dict[str, Any], codigo: str) -> dict[str, Any]:
    return next(a for a in cuerpo["alumnos"] if a["codigo"] == codigo)


def _celda(
    cuerpo: dict[str, Any], alumno: str, codigo: str, nota: Any
) -> dict[str, Any]:
    detalle = _alumno(cuerpo, alumno)["detalle_id"]
    return {"detalle_id": detalle, "codigo": codigo, "nota": nota}


async def test_lee_las_notas_de_la_seccion(cuentas: Any, seccion: int):
    r = await _pedir(cuentas[1], seccion)
    assert r.status_code == 200
    c = r.json()
    assert [(e["codigo"], e["peso"], e["editable"]) for e in c["evaluaciones"]] == [
        ("P1U1", 25, False),
        ("P1U2", 25, False),
        ("P1U3", 25, False),
        ("P1U4", 25, True),
    ]
    assert [(u["numero"], u["vencida"]) for u in c["unidades"]] == [
        (1, True),
        (2, True),
        (3, True),
        (4, False),
    ]
    assert c["unidades"][3] == {"numero": 4, "limite": "2026-12-18", "vencida": False}
    assert c["acta_cerrada"] is False
    assert _alumno(c, ALVARADO)["notas"] == {
        "P1U1": 12,
        "P1U2": 14,
        "P1U3": 13,
        "P1U4": 15,
    }
    assert _alumno(c, ALVARADO)["prom_final"] == 14  # 13,5 sube
    assert _alumno(c, CASTILLO)["notas"]["P1U4"] is None
    registradas = sum(a["notas"]["P1U4"] is not None for a in c["alumnos"])
    assert c["resumen"] == {
        "alumnos": len(c["alumnos"]),
        "registradas": registradas,
        "esperadas": len(c["alumnos"]),
    }
    assert 0 < registradas < len(c["alumnos"])


async def test_guarda_decimales_borra_y_deja_una_entrada_de_auditoria(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    antes = (await _pedir(cuentas[1], seccion)).json()
    celdas = [
        _celda(antes, ALVARADO, "P1U4", 14.25),
        _celda(antes, CASTILLO, "P1U4", 0),
        _celda(antes, BENDEZU, "P1U4", None),
    ]
    r = await _pedir(cuentas[1], seccion, celdas)
    assert r.status_code == 200
    assert _alumno(r.json(), ALVARADO)["notas"]["P1U4"] == 14.25
    assert _alumno(r.json(), CASTILLO)["notas"]["P1U4"] == 0
    assert _alumno(r.json(), BENDEZU)["notas"]["P1U4"] is None
    assert (await _pedir(cuentas[1], seccion)).json() == r.json()

    (entrada,) = (
        await sesion_demo.scalars(
            select(Auditoria).where(
                Auditoria.tabla == "seccion", Auditoria.registro_id == seccion
            )
        )
    ).all()
    assert entrada.accion == "actualizar"
    d = {c: _alumno(antes, c)["detalle_id"] for c in (ALVARADO, CASTILLO, BENDEZU)}
    assert entrada.cambios == {
        "notas": {
            "antes": [
                {"detalle_id": d[ALVARADO], "codigo": "P1U4", "nota": "15.00"},
                {"detalle_id": d[CASTILLO], "codigo": "P1U4", "nota": None},
                {"detalle_id": d[BENDEZU], "codigo": "P1U4", "nota": "18.00"},
            ],
            "despues": [
                {"detalle_id": d[ALVARADO], "codigo": "P1U4", "nota": "14.25"},
                {"detalle_id": d[CASTILLO], "codigo": "P1U4", "nota": "0.00"},
                {"detalle_id": d[BENDEZU], "codigo": "P1U4", "nota": None},
            ],
        }
    }


async def test_el_promedio_final_lo_calcula_el_backend_con_la_mitad_hacia_arriba(
    cuentas: Any, seccion: int
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    r = await _pedir(cuentas[1], seccion, [_celda(leida, ALVARADO, "P1U4", 3)])
    assert _alumno(r.json(), ALVARADO)["prom_final"] == 11  # (12+14+13+3)/4 = 10,5


async def test_guardar_lo_mismo_o_nada_no_audita(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    igual = _celda(leida, ALVARADO, "P1U4", 15)
    for celdas in ([igual], []):
        r = await _pedir(cuentas[1], seccion, celdas)
        assert (r.status_code, r.json()) == (200, leida)
    entradas = await sesion_demo.scalar(
        select(Auditoria.id).where(
            Auditoria.tabla == "seccion", Auditoria.registro_id == seccion
        )
    )
    assert entradas is None


@pytest.mark.parametrize(
    ("nota", "detalle"),
    [(-1, RANGO), (20.01, RANGO), (14.255, RANGO), (21, RANGO), ("x", None)],
)
async def test_nota_invalida_responde_422_y_no_guarda_ni_las_buenas(
    cuentas: Any, seccion: int, nota: Any, detalle: str | None
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    celdas = [
        _celda(leida, ALVARADO, "P1U4", 10),
        _celda(leida, CASTILLO, "P1U4", nota),
    ]
    r = await _pedir(cuentas[1], seccion, celdas)
    assert r.status_code == 422
    if detalle:
        assert r.json() == {"detail": detalle}
    assert (await _pedir(cuentas[1], seccion)).json() == leida


@pytest.mark.parametrize(
    ("cambio", "detalle"),
    [
        ({"codigo": "XX"}, "Hay una evaluación que no existe."),
        ({"detalle_id": 999_999_999}, "Hay un alumno que no es de esta sección."),
        ({"duplicada": True}, "Hay una nota repetida."),
    ],
)
async def test_celdas_que_no_existen_o_repetidas_responden_422(
    cuentas: Any, seccion: int, cambio: dict[str, Any], detalle: str
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    celda = _celda(leida, ALVARADO, "P1U4", 10)
    celdas = [celda, celda] if cambio.get("duplicada") else [celda | cambio]
    r = await _pedir(cuentas[1], seccion, celdas)
    assert (r.status_code, r.json()) == (422, {"detail": detalle})
    assert (await _pedir(cuentas[1], seccion)).json() == leida


async def test_editar_una_unidad_cerrada_responde_409_y_no_guarda_ni_las_buenas(
    cuentas: Any, seccion: int
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    celdas = [
        _celda(leida, ALVARADO, "P1U4", 10),  # abierta
        _celda(leida, CASTILLO, "P1U1", 20),  # vencida
    ]
    r = await _pedir(cuentas[1], seccion, celdas)
    assert (r.status_code, r.json()) == (409, {"detail": CERRADA})
    assert (await _pedir(cuentas[1], seccion)).json() == leida


async def test_corrige_antes_del_plazo_y_ambos_guardados_quedan_auditados(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    for nota in (10, 11):
        r = await _pedir(cuentas[1], seccion, [_celda(leida, ALVARADO, "P1U4", nota)])
        assert r.status_code == 200
        assert _alumno(r.json(), ALVARADO)["notas"]["P1U4"] == nota
    entradas = (
        await sesion_demo.scalars(
            select(Auditoria)
            .where(Auditoria.tabla == "seccion", Auditoria.registro_id == seccion)
            .order_by(Auditoria.id)
        )
    ).all()
    assert [e.cambios["notas"]["despues"][0]["nota"] for e in entradas] == [
        "10.00",
        "11.00",
    ]


async def test_la_u4_vencida_ya_no_se_edita(
    cuentas: Any, seccion: int, monkeypatch: pytest.MonkeyPatch
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))  # vence el 18-12
    cerrada = (await _pedir(cuentas[1], seccion)).json()
    assert not any(e["editable"] for e in cerrada["evaluaciones"])
    assert cerrada["resumen"]["esperadas"] == 0
    r = await _pedir(cuentas[1], seccion, [_celda(leida, ALVARADO, "P1U4", 10)])
    assert (r.status_code, r.json()) == (409, {"detail": CERRADA})


async def test_la_ruta_de_publicar_ya_no_existe(cuentas: Any, seccion: int):
    app.dependency_overrides[claims_del_token] = lambda: cuentas[1]
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            r = await ac.post(f"/api/v1/secciones/{seccion}/unidades/4/publicar")
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 404


async def test_solo_la_unidad_vigente_por_calendario_es_editable(
    cuentas: Any, seccion: int, monkeypatch: pytest.MonkeyPatch
):
    # Semana 2: la vigente es la U1; la U4, sin vencer, todavía no le toca.
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 9, 10))
    leida = (await _pedir(cuentas[1], seccion)).json()
    assert [e["codigo"] for e in leida["evaluaciones"] if e["editable"]] == ["P1U1"]
    r = await _pedir(cuentas[1], seccion, [_celda(leida, ALVARADO, "P1U4", 10)])
    assert (r.status_code, r.json()) == (409, {"detail": CERRADA})


async def test_el_detalle_de_otra_seccion_no_se_acepta(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    otro = await sesion_demo.scalar(
        select(Calificacion.detalle_id)
        .join(Evaluacion)
        .where(Evaluacion.seccion_id != seccion)
        .limit(1)
    )
    celda = _celda(leida, ALVARADO, "P1U4", 10) | {"detalle_id": otro}
    r = await _pedir(cuentas[1], seccion, [celda])
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "Hay un alumno que no es de esta sección."},
    )


@pytest.mark.parametrize("cuerpo", [None, [], "excel"])
async def test_seccion_ajena_y_estudiante_403_y_sin_token_401(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    cuerpo: Any,
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != int(cuentas[1]["external_id"]))
    )
    assert ajena is not None
    excel = cuerpo == "excel"
    notas = None if excel else cuerpo
    for seccion_id in (ajena, 999_999):
        r = await _pedir(cuentas[1], seccion_id, notas, excel=excel)
        assert r.status_code == 403
    assert (await _pedir(cuentas[0], seccion, notas, excel=excel)).status_code == 403
    assert (await _pedir(None, seccion, notas, excel=excel)).status_code == 401


async def test_exporta_a_excel_con_las_columnas_y_notas_como_numeros(
    cuentas: Any, seccion: int
):
    leida = (await _pedir(cuentas[1], seccion)).json()
    celda = _celda(leida, ALVARADO, "P1U4", 14.5)
    assert (await _pedir(cuentas[1], seccion, [celda])).status_code == 200

    r = await _pedir(cuentas[1], seccion, excel=True)
    assert r.status_code == 200
    assert r.headers["content-type"] == _XLSX
    assert (
        r.headers["content-disposition"]
        == 'attachment; filename="Notas_ISEE504_02S.xlsx"'
    )
    filas = list(load_workbook(BytesIO(r.content)).active.iter_rows(values_only=True))  # type: ignore[union-attr]
    assert filas[0] == (
        "N.º",
        "Código",
        "Apellidos y nombres",
        "P1U1 (25 %)",
        "P1U2 (25 %)",
        "P1U3 (25 %)",
        "P1U4 (25 %)",
        "PROM FINAL",
    )
    assert len(filas) == 1 + len(leida["alumnos"])
    assert [f[0] for f in filas[1:]] == list(range(1, len(filas)))
    por_codigo = {f[1]: f for f in filas[1:]}
    assert por_codigo[ALVARADO][2] == "Alvarado Ccori, Diego Armando"
    assert por_codigo[ALVARADO][3:] == (12, 14, 13, 14.5, 13)  # 13,375 → 13
    assert por_codigo[CASTILLO][6] is None


async def test_solo_la_unidad_vigente_es_editable(
    cuentas: Any, seccion: int, monkeypatch: pytest.MonkeyPatch
):
    """La vigente es la primera unidad que no venció (regla 11)."""
    leida = (await _pedir(cuentas[1], seccion)).json()
    limites = [date.fromisoformat(u["limite"]) for u in leida["unidades"]]

    def editables(cuerpo: dict[str, Any]) -> list[str]:
        return [e["codigo"] for e in cuerpo["evaluaciones"] if e["editable"]]

    for hoy, vigente in [
        (limites[0] - timedelta(days=30), "P1U1"),
        (limites[0], "P1U1"),  # el último día todavía se edita
        (limites[0] + timedelta(days=1), "P1U2"),
        (limites[1] + timedelta(days=1), "P1U3"),
        (limites[2] + timedelta(days=1), "P1U4"),
    ]:
        monkeypatch.setattr(settings, "fecha_demo", hoy)
        cuerpo = (await _pedir(cuentas[1], seccion)).json()
        assert editables(cuerpo) == [vigente]
        assert cuerpo["resumen"]["esperadas"] == len(cuerpo["alumnos"])

    monkeypatch.setattr(settings, "fecha_demo", limites[0] - timedelta(days=30))
    cuerpo = (await _pedir(cuentas[1], seccion)).json()
    otra = _celda(cuerpo, ALVARADO, "P1U4", 10)
    r = await _pedir(cuentas[1], seccion, [otra])
    assert (r.status_code, r.json()) == (409, {"detail": CERRADA})
    propia = _celda(cuerpo, ALVARADO, "P1U1", 17)
    r = await _pedir(cuentas[1], seccion, [propia])
    assert r.status_code == 200
    assert _alumno(r.json(), ALVARADO)["notas"]["P1U1"] == 17


async def test_al_vencer_la_u4_el_acta_se_cierra_sola_una_vez_y_queda_auditada(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    antes = await _pedir(cuentas[1], seccion)
    assert antes.json()["acta_cerrada"] is False
    assert await sesion_demo.get(Acta, seccion) is None

    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    for _ in range(2):  # la segunda lectura no duplica nada
        cuerpo = (await _pedir(cuentas[1], seccion)).json()
        assert cuerpo["acta_cerrada"] is True
        assert not any(e["editable"] for e in cuerpo["evaluaciones"])

    sesion_demo.expire_all()
    acta = await sesion_demo.get_one(Acta, seccion)
    assert acta.cerrada_por is None
    assert acta.cerrada_en == datetime(2026, 12, 18, 23, 59, tzinfo=LIMA)
    entradas = (
        await sesion_demo.scalars(
            select(Auditoria).where(
                Auditoria.tabla == "acta", Auditoria.registro_id == seccion
            )
        )
    ).all()
    assert [(e.accion, e.usuario_id) for e in entradas] == [("crear", None)]
