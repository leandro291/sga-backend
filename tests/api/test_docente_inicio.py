from datetime import date, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import LIMA
from app.main import app
from app.modules.programacion import service

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def a_las_11_20(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        service, "ahora", lambda: datetime(2026, 12, 3, 11, 20, tzinfo=LIMA)
    )


async def _inicio(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/docente/inicio")
    finally:
        app.dependency_overrides.clear()


async def test_clases_del_jueves_con_su_estado(cuentas: Any):
    r = await _inicio(cuentas[1])
    assert r.status_code == 200
    inicio = r.json()
    assert (inicio["fecha"], inicio["hora"], inicio["periodo"]) == (
        "2026-12-03",
        "11:20:00",
        "2026B",
    )
    assert [
        (c["curso"], c["seccion"], c["tipo"], c["inicio"], c["fin"], c["estado"])
        for c in inicio["clases"]
    ] == [
        (
            "Sistemas Digitales",
            "02S",
            "T",
            "08:00:00",
            "09:40:00",
            "terminada",
        ),
        ("Sistemas Digitales", "02S", "P", "09:40:00", "13:00:00", "ahora"),
    ]
    assert inicio["clases"][1]["aula"] == "Aula 302"


async def test_viernes_trae_los_bloques_de_grupo(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 4))
    clases = (await _inicio(cuentas[1])).json()["clases"]
    assert [
        (c["curso"], c["seccion"], c["tipo"], c["inicio"], c["grupo"]) for c in clases
    ] == [
        ("Física II", "03S", "T", "08:00:00", None),
        ("Física II", "03S", "L", "11:20:00", "90G"),
    ]


async def test_domingo_sin_clases_pero_con_secciones_y_calendario(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 6))
    inicio = (await _inicio(cuentas[1])).json()
    assert inicio["clases"] == []
    assert len(inicio["secciones"]) == 3
    assert len(inicio["calendario"]) == 8
    fisica = next(s for s in inicio["secciones"] if s["curso_codigo"] == "ISEE302")
    assert fisica["enlace_clase"] is None
    assert [(b["tipo"], b["grupo"]) for b in fisica["bloques"]] == [
        ("T", None),
        ("L", "90G"),
    ]


async def test_el_estudiante_recibe_403_y_sin_token_401(cuentas: Any):
    assert (await _inicio(cuentas[0])).status_code == 403
    sin_token = await _inicio(None)
    assert sin_token.status_code == 401
    assert sin_token.json()["detail"] == "Inicia sesión para continuar."
