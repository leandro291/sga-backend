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
from app.modules.estructura_academica.models import Carrera
from app.modules.evaluacion.models import Acta
from app.modules.planes_estudio.models import PlanEstudios

pytestmark = pytest.mark.anyio


async def _get(claims: dict[str, str] | None, ruta: str) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1/estudiante/{ruta}")
    finally:
        app.dependency_overrides.clear()


async def _plan(claims: dict[str, str] | None) -> Response:
    return await _get(claims, "plan-academico")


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
    r = await _plan(cuentas[0])
    assert r.status_code == 200
    otro = r.json()["planes"][0]["id"]
    assert (await _get(cuentas[0], f"planes/{otro}")).status_code == 200
    despues = [
        await sesion_demo.scalar(select(func.count()).select_from(t))
        for t in (Acta, Auditoria)
    ]
    assert despues == antes


async def test_cursos_de_otros_planes(cuentas: Any):
    ids = {
        p["nombre"][-4:]: p["id"] for p in (await _plan(cuentas[0])).json()["planes"]
    }
    planes: dict[str, Any] = {}
    for anio in ("2019", "2026"):
        r = await _get(cuentas[0], f"planes/{ids[anio]}")
        assert r.status_code == 200
        planes[anio] = r.json()
    assert [len(planes[a]["cursos"]) for a in ("2019", "2026")] == [66, 64]
    nuevo = planes["2026"]
    assert set(nuevo) == {"ciclos", "cursos"}
    assert not {"estado", "nota", "periodo"} & set(nuevo["cursos"][0])
    assert "MB-101" in {c["codigo"] for c in nuevo["cursos"]}
    assert any(c["requisitos"] for c in nuevo["cursos"])
    assert [c["ciclo"] for c in nuevo["ciclos"]] == list(range(1, 11))
    assert sum(c["cursos"] for c in nuevo["ciclos"]) == 64
    assert sum(c["creditos"] for c in nuevo["ciclos"]) == 219
    assert not any(
        c["aprobados"] or c["cursando"] or c["por_llevar"] for c in nuevo["ciclos"]
    )


async def test_permisos_y_404_de_un_plan(cuentas: Any, sesion_demo: AsyncSession):
    ruta = f"planes/{(await _plan(cuentas[0])).json()['planes'][0]['id']}"
    assert (await _get(cuentas[1], ruta)).status_code == 403
    assert (await _get(None, ruta)).status_code == 401
    assert (await _get(cuentas[0], "planes/999999")).status_code == 404

    carrera = await sesion_demo.scalar(select(Carrera))
    assert carrera is not None
    otra = Carrera(escuela_id=carrera.escuela_id, nombre="Carrera de prueba")
    sesion_demo.add(otra)
    await sesion_demo.flush()
    ajeno = PlanEstudios(
        carrera_id=otra.id,
        nombre="Plan ajeno",
        resolucion="Res. de prueba",
        vigente_desde="2026A",
        estado="vigente",
        creditos_electivos=0,
    )
    sesion_demo.add(ajeno)
    await sesion_demo.commit()
    try:
        assert (await _get(cuentas[0], f"planes/{ajeno.id}")).status_code == 404
    finally:
        await sesion_demo.delete(ajeno)
        await sesion_demo.flush()  # sin relationship(), el orden no es automático
        await sesion_demo.delete(otra)
        await sesion_demo.commit()


async def test_aparece_en_docs():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r = await ac.get("/openapi.json")
    rutas = r.json()["paths"]
    for ruta, codigos in (
        ("plan-academico", {"200", "401", "403"}),
        ("planes/{plan_id}", {"200", "401", "403", "404", "422"}),
    ):
        assert codigos <= set(rutas[f"/api/v1/estudiante/{ruta}"]["get"]["responses"])
