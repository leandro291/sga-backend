from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.models import Acta

pytestmark = pytest.mark.anyio


async def _plan(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/plan-academico")
    finally:
        app.dependency_overrides.clear()


async def test_plan_de_alejandra(cuentas: Any):
    r = await _plan(cuentas[0])
    assert r.status_code == 200
    plan = r.json()
    assert set(plan) == {
        "estudiante",
        "plan",
        "planes",
        "resumen",
        "ciclos",
        "cursos",
        "equivalencias",
    }
    assert plan["estudiante"] == {
        "codigo": "2415210318",
        "ingreso": "2024B",
        "sede": "Callao",
        "ciclo_actual": 5,
    }
    assert plan["plan"]["nombre"] == "Plan de estudios 2023"
    assert [(p["cursos"], p["propio"]) for p in plan["planes"]] == [
        (66, False),
        (66, True),
        (64, False),
    ]
    por_estado: dict[str, set[str]] = {}
    for c in plan["cursos"]:
        por_estado.setdefault(f"{c['ciclo']}-{c['estado']}", set()).add(c["codigo"])
    for ciclo in (1, 2, 3, 4):
        assert f"{ciclo}-cursando" not in por_estado
    assert por_estado["3-habilitado"] == {"ISEE304"}
    assert por_estado["4-habilitado"] == {"ISEE406"}
    assert len(por_estado["5-cursando"]) == 5
    aprobado = next(c for c in plan["cursos"] if c["codigo"] == "ISEG101")
    assert (aprobado["nota"], aprobado["periodo"]) == (15, "2024B")
    assert plan["resumen"]["cursos_aprobados"] == 26
    assert plan["resumen"]["promedio_ponderado"] == 14.37
    assert [c["aprobados"] for c in plan["ciclos"][:5]] == [7, 7, 6, 6, 0]
    equivalencias = plan["equivalencias"]
    assert equivalencias["plan"] == "Plan de estudios 2026"
    assert len(equivalencias["filas"]) == 66
    assert {f["codigo"] for f in equivalencias["filas"] if f["tipo"] is None} == {
        "ISEG206"
    }


async def test_permisos(cuentas: Any):
    assert (await _plan(cuentas[1])).status_code == 403
    assert (await _plan(None)).status_code == 401


async def test_solo_lee(
    cuentas: Any, sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """Con la U4 de 2026B vencida (acta por cerrar), pedir el plan no crea actas ni
    auditoría."""
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 20))
    antes = [
        await sesion_demo.scalar(select(func.count()).select_from(t))
        for t in (Acta, Auditoria)
    ]
    assert (await _plan(cuentas[0])).status_code == 200
    despues = [
        await sesion_demo.scalar(select(func.count()).select_from(t))
        for t in (Acta, Auditoria)
    ]
    assert despues == antes


async def test_aparece_en_docs():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    respuestas = r.json()["paths"]["/api/v1/estudiante/plan-academico"]["get"][
        "responses"
    ]
    assert {"200", "401", "403"} <= set(respuestas)
