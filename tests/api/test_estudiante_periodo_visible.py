"""Sin matrícula en el periodo en curso, se ve el próximo que ya matriculó."""

from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app

pytestmark = pytest.mark.anyio


async def _get(ruta: str, claims: dict[str, str]) -> Response:
    app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get(f"/api/v1/estudiante{ruta}")
    finally:
        app.dependency_overrides.clear()


@pytest.fixture(params=["borrador en el periodo en curso", "vacaciones"])
def solo_2027a(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Las dos formas de no tener nada que ver en el periodo en curso."""
    request.getfixturevalue("completada_2027a_alejandra")
    if request.param == "vacaciones":
        monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 20))
    else:
        request.getfixturevalue("en_borrador")


async def test_cursos_y_calificaciones_muestran_el_proximo(
    cuentas: Any, solo_2027a: None
):
    cursos = (await _get("/cursos", cuentas[0])).json()["periodos"]
    assert (cursos[0]["codigo"], cursos[0]["estado"]) == ("2027A", "en_curso")
    assert cursos[0]["cursos"][0]["horario"]
    notas = (await _get("/calificaciones", cuentas[0])).json()["periodos"]
    assert notas[0]["periodo"] == "2027A"
    assert notas[0]["cursos"]


@pytest.mark.parametrize("ruta", ["/material", "/asistencia"])
async def test_material_y_asistencia_muestran_el_proximo(
    cuentas: Any, solo_2027a: None, ruta: str
):
    cuerpo = (await _get(ruta, cuentas[0])).json()
    assert cuerpo["periodo"]["codigo"] == "2027A"
    assert cuerpo["semana_actual"] is None
    assert cuerpo["secciones"]


async def test_el_excel_del_horario_es_el_del_proximo(cuentas: Any, solo_2027a: None):
    r = await _get("/horario/excel", cuentas[0])
    assert r.status_code == 200
    assert "2027A" in r.headers["content-disposition"]


@pytest.mark.parametrize("ruta", ["/material", "/asistencia"])
async def test_con_matricula_en_curso_no_cambia(
    cuentas: Any, completada_2027a_alejandra: int, ruta: str
):
    assert (await _get(ruta, cuentas[0])).json()["periodo"]["codigo"] == "2026B"
