from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import ahora
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.models import Calificacion, Evaluacion
from app.modules.programacion.models import Seccion

pytestmark = pytest.mark.anyio

# ISEE504 02S en el seed: 4 × 25, con U1 a U3 vencidas y publicadas y la U4 abierta.
ORIGINAL = {"P1U1": 25, "P1U2": 25, "P1U3": 25, "P1U4": 25}
CON_EF = ORIGINAL | {"P1U4": 15, "EF": 10}


@pytest.fixture
async def seccion(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
) -> AsyncIterator[int]:
    """El `id` de ISEE504 02S; al terminar, la deja como en el seed."""
    i = secciones_2026b["ISEE504", "02S"]
    yield i
    await sesion_demo.rollback()
    suyas = Evaluacion.seccion_id == i
    nuevas = select(Evaluacion.id).where(suyas, Evaluacion.codigo.not_in(ORIGINAL))
    await sesion_demo.execute(
        delete(Calificacion).where(Calificacion.evaluacion_id.in_(nuevas))
    )
    await sesion_demo.execute(
        delete(Evaluacion).where(suyas, Evaluacion.codigo.not_in(ORIGINAL))
    )
    await sesion_demo.execute(update(Evaluacion).where(suyas).values(peso=25))
    await sesion_demo.execute(
        update(Evaluacion)
        .where(suyas, Evaluacion.codigo == "P1U4")
        .values(publicada_en=None)
    )
    await sesion_demo.execute(delete(Auditoria).where(Auditoria.tabla == "seccion"))
    await sesion_demo.commit()


async def _pedir(
    claims: dict[str, str] | None,
    seccion_id: int,
    pesos: dict[str, int] | list[tuple[str, int]] | None = None,
) -> Response:
    """`GET` de la fórmula o, si se dan pesos, `PUT`."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    ruta = f"/api/v1/secciones/{seccion_id}/formula"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            if pesos is None:
                return await ac.get(ruta)
            pares = pesos.items() if isinstance(pesos, dict) else pesos
            cuerpo = [{"codigo": c, "peso": p} for c, p in pares]
            return await ac.put(ruta, json={"evaluaciones": cuerpo})
    finally:
        app.dependency_overrides.clear()


def _pesos(cuerpo: dict[str, Any]) -> dict[str, int]:
    return {e["codigo"]: e["peso"] for e in cuerpo["evaluaciones"]}


async def test_formula_del_seed_con_u1_a_u3_bloqueadas(cuentas: Any, seccion: int):
    r = await _pedir(cuentas[1], seccion)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["bloqueada"] is False
    assert cuerpo["evaluaciones"][0] == {
        "codigo": "P1U1",
        "nombre": "Práctica calificada 1 · Unidad 1",
        "unidad": 1,
        "peso": 25,
        "obligatoria": True,
        "bloqueada": True,
    }
    assert _pesos(cuerpo) == ORIGINAL
    assert [e["bloqueada"] for e in cuerpo["evaluaciones"]] == [True] * 3 + [False]
    assert cuerpo["disponibles"] == [
        {"codigo": "EF", "nombre": "Examen final", "unidad": 4},
        {"codigo": "IF", "nombre": "Investigación formativa", "unidad": 4},
        {"codigo": "RS", "nombre": "Responsabilidad social", "unidad": 4},
    ]


async def test_agrega_cambia_y_quita_en_la_unidad_abierta_y_queda_auditado(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    r = await _pedir(cuentas[1], seccion, CON_EF)
    assert r.status_code == 200
    assert _pesos(r.json()) == CON_EF
    assert [e["codigo"] for e in r.json()["disponibles"]] == ["IF", "RS"]
    assert (await _pedir(cuentas[1], seccion)).json() == r.json()

    # Cambia EF por IF y vuelve a repartir el 25 % de la U4.
    con_if = ORIGINAL | {"P1U4": 20, "IF": 5}
    r = await _pedir(cuentas[1], seccion, con_if)
    assert r.status_code == 200
    assert _pesos(r.json()) == con_if

    entradas = (
        await sesion_demo.scalars(
            select(Auditoria)
            .where(Auditoria.tabla == "seccion", Auditoria.registro_id == seccion)
            .order_by(Auditoria.id)
        )
    ).all()
    assert [e.accion for e in entradas] == ["actualizar", "actualizar"]
    assert entradas[0].cambios == {
        "formula": {
            "antes": [{"codigo": c, "peso": p} for c, p in ORIGINAL.items()],
            "despues": [{"codigo": c, "peso": p} for c, p in CON_EF.items()],
        }
    }


@pytest.mark.parametrize(
    ("pesos", "detalle"),
    [
        (ORIGINAL | {"P1U4": 15}, "Los pesos suman 90 %; deben sumar 100 %."),
        (CON_EF | {"EF": 0, "P1U4": 25}, "Cada peso debe estar entre 1 y 100."),
        (ORIGINAL | {"P1U4": 101}, "Cada peso debe estar entre 1 y 100."),
        (ORIGINAL | {"P1U4": 15, "XX": 10}, "Hay una evaluación que no existe."),
        (
            [*CON_EF.items(), ("EF", 10)],
            "Hay una evaluación repetida.",
        ),
        (
            {"P1U1": 25, "P1U2": 25, "P1U3": 25, "EF": 25},
            "No se puede quitar: Práctica calificada 1 · Unidad 4.",
        ),
    ],
)
async def test_formula_invalida_responde_422_y_nada_cambia(
    cuentas: Any, seccion: int, pesos: Any, detalle: str
):
    r = await _pedir(cuentas[1], seccion, pesos)
    assert (r.status_code, r.json()) == (422, {"detail": detalle})
    assert _pesos((await _pedir(cuentas[1], seccion)).json()) == ORIGINAL


@pytest.mark.parametrize(
    "pesos",
    [
        ORIGINAL | {"P1U1": 20, "P1U4": 30},  # cambia una unidad cerrada
        ORIGINAL | {"P1U4": 15, "EP": 10},  # agrega en la U2, cerrada
    ],
)
async def test_tocar_una_unidad_cerrada_responde_409(
    cuentas: Any, seccion: int, pesos: dict[str, int]
):
    r = await _pedir(cuentas[1], seccion, pesos)
    assert r.status_code == 409
    assert r.json() == {
        "detail": "Las unidades publicadas o vencidas no se pueden cambiar."
    }
    assert _pesos((await _pedir(cuentas[1], seccion)).json()) == ORIGINAL


async def test_quitar_una_evaluacion_con_notas_responde_409(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    assert (await _pedir(cuentas[1], seccion, CON_EF)).status_code == 200
    ef = await sesion_demo.scalar(
        select(Evaluacion.id).where(
            Evaluacion.seccion_id == seccion, Evaluacion.codigo == "EF"
        )
    )
    detalle = await sesion_demo.scalar(
        select(Calificacion.detalle_id)
        .join(Evaluacion)
        .where(Evaluacion.seccion_id == seccion)
        .limit(1)
    )
    sesion_demo.add(
        Calificacion(evaluacion_id=ef, detalle_id=detalle, nota=Decimal(15))
    )
    await sesion_demo.commit()

    r = await _pedir(cuentas[1], seccion, ORIGINAL)
    assert r.status_code == 409
    assert r.json() == {"detail": "No se puede quitar Examen final: ya tiene notas."}
    assert _pesos((await _pedir(cuentas[1], seccion)).json()) == CON_EF


@pytest.mark.parametrize("motivo", ["publicada", "vencida"])
async def test_sin_unidades_abiertas_sale_bloqueada_y_no_se_guarda(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    motivo: str,
):
    if motivo == "publicada":
        await sesion_demo.execute(
            update(Evaluacion)
            .where(Evaluacion.seccion_id == seccion, Evaluacion.codigo == "P1U4")
            .values(publicada_en=ahora())
        )
        await sesion_demo.commit()
    else:  # la U4 vence el 18-12
        monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    cuerpo = (await _pedir(cuentas[1], seccion)).json()
    assert (cuerpo["bloqueada"], cuerpo["disponibles"]) == (True, [])
    assert all(e["bloqueada"] for e in cuerpo["evaluaciones"])
    assert (await _pedir(cuentas[1], seccion, CON_EF)).status_code == 409


async def test_seccion_sin_evaluaciones_sale_bloqueada(
    cuentas: Any, seccion: int, sesion_demo: AsyncSession
):
    modelo = await sesion_demo.get_one(Seccion, seccion)
    vacia = Seccion(
        periodo_id=modelo.periodo_id,
        curso_id=modelo.curso_id,
        codigo="99S",
        docente_id=modelo.docente_id,
        cupo=10,
    )
    sesion_demo.add(vacia)
    await sesion_demo.commit()
    try:
        leida = await _pedir(cuentas[1], vacia.id)
        guardada = await _pedir(cuentas[1], vacia.id, ORIGINAL)
    finally:
        await sesion_demo.execute(delete(Seccion).where(Seccion.id == vacia.id))
        await sesion_demo.commit()
    assert leida.json() == {"bloqueada": True, "evaluaciones": [], "disponibles": []}
    assert guardada.status_code == 409


@pytest.mark.parametrize("pesos", [None, ORIGINAL])
async def test_seccion_ajena_y_estudiante_403_y_sin_token_401(
    cuentas: Any,
    seccion: int,
    sesion_demo: AsyncSession,
    pesos: dict[str, int] | None,
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != int(cuentas[1]["external_id"]))
    )
    assert ajena is not None
    for seccion_id in (ajena, 999_999):
        assert (await _pedir(cuentas[1], seccion_id, pesos)).status_code == 403
    assert (await _pedir(cuentas[0], seccion, pesos)).status_code == 403
    assert (await _pedir(None, seccion, pesos)).status_code == 401
