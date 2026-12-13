from datetime import date
from io import BytesIO
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from openpyxl import load_workbook

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app

pytestmark = pytest.mark.anyio

COLUMNAS = (
    "Día",
    "Inicio",
    "Fin",
    "Código",
    "Curso",
    "Sección",
    "Grupo",
    "Tipo",
    "Aula",
    "Docente",
)
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]


async def _excel(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/horario/excel")
    finally:
        app.dependency_overrides.clear()


async def test_excel_con_las_clases_del_periodo_en_curso(cuentas: Any):
    r = await _excel(cuentas[0])  # hoy = 2026-12-03
    assert r.status_code == 200
    assert r.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert r.headers["content-disposition"] == (
        'attachment; filename="Horario_2026B.xlsx"'
    )
    ws = load_workbook(BytesIO(r.content)).active
    assert ws is not None
    assert ws.title == "Horario"
    columnas, *filas = ws.iter_rows(values_only=True)
    assert columnas == COLUMNAS
    assert len(filas) == 10
    assert filas[0][0] == "Lunes"
    orden = [(DIAS.index(str(f[0])), str(f[1])) for f in filas]
    assert orden == sorted(orden)
    laboratorio = next(f for f in filas if f[3] == "ISEE503" and f[7] == "Laboratorio")
    assert laboratorio == (
        "Miércoles",
        "08:00",
        "11:20",
        "ISEE503",
        "Programación Web II",
        "01S",
        "90G",
        "Laboratorio",
        "Lab. de Cómputo 2",
        "Ing. Rosa Huamaní",
    )


async def test_sin_periodo_en_curso_responde_404(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 20))
    r = await _excel(cuentas[0])
    assert (r.status_code, r.json()) == (
        404,
        {"detail": "No tienes clases en este periodo."},
    )


async def test_con_la_matricula_en_borrador_responde_404(
    cuentas: Any, en_borrador: None
):
    r = await _excel(cuentas[0])  # periodo en curso, pero sin matrícula completada
    assert (r.status_code, r.json()) == (
        404,
        {"detail": "No tienes clases en este periodo."},
    )


async def test_permisos(cuentas: Any):
    assert (await _excel(cuentas[1])).status_code == 403
    assert (await _excel(None)).status_code == 401
