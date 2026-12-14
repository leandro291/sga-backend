from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app

pytestmark = pytest.mark.anyio


async def _cursos(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/cursos")
    finally:
        app.dependency_overrides.clear()


async def test_periodos_del_mas_nuevo_al_mas_viejo_sin_el_borrador(cuentas: Any):
    r = await _cursos(cuentas[0])  # hoy = 2026-12-03; 2027A está en borrador
    assert r.status_code == 200
    periodos = r.json()["periodos"]
    assert [(p["codigo"], p["estado"]) for p in periodos] == [
        ("2026B", "en_curso"),
        ("2026A", "finalizado"),
        ("2025B", "finalizado"),
        ("2025A", "finalizado"),
        ("2024B", "finalizado"),
    ]
    assert (periodos[0]["inicio"], periodos[0]["fin"]) == ("2026-08-31", "2026-12-19")
    assert len(periodos[1]["cursos"]) == 6


async def test_cursos_con_docente_horario_y_enlace(cuentas: Any):
    cursos = (await _cursos(cuentas[0])).json()["periodos"][0]["cursos"]
    assert [c["codigo"] for c in cursos] == [f"ISEE50{n}" for n in range(1, 6)]
    assert [c["codigo"] for c in cursos if c["enlace_clase"]] == ["ISEE503"]
    assert cursos[2] == {
        "codigo": "ISEE503",
        "nombre": "Programación Web II",
        "seccion": "01S",
        "docente": "Ing. Rosa Huamaní",
        "enlace_clase": "https://example.com/aula-virtual/isee503-01s",
        "horario": [
            {
                "tipo": "T",
                "dia": 1,
                "inicio": "13:50:00",
                "fin": "15:30:00",
                "aula": "Aula 301",
                "grupo": None,
            },
            {
                "tipo": "L",
                "dia": 3,
                "inicio": "08:00:00",
                "fin": "11:20:00",
                "aula": "Lab. de Cómputo 2",
                "grupo": "90G",
            },
        ],
    }


@pytest.mark.parametrize(
    ("fecha", "estado"),
    [
        (date(2026, 8, 30), "en_curso"),  # no empieza, pero es el que se ve
        (date(2026, 8, 31), "en_curso"),
        (date(2026, 12, 19), "en_curso"),
        (date(2026, 12, 20), "finalizado"),
    ],
)
async def test_estado_del_periodo_en_sus_limites(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch, fecha: date, estado: str | None
):
    monkeypatch.setattr(settings, "fecha_demo", fecha)
    periodos = (await _cursos(cuentas[0])).json()["periodos"]
    assert {p["codigo"]: p["estado"] for p in periodos}.get("2026B") == estado


async def test_2027a_completada_no_sale_hasta_que_empiece(
    cuentas: Any, completada_2027a_alejandra: int
):
    periodos = (await _cursos(cuentas[0])).json()["periodos"]
    assert periodos[0]["codigo"] == "2026B"
    assert "2027A" not in [p["codigo"] for p in periodos]


async def test_permisos(cuentas: Any):
    assert (await _cursos(cuentas[1])).status_code == 403
    assert (await _cursos(None)).status_code == 401
