from collections.abc import AsyncIterator
from datetime import date, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import LIMA
from app.main import app
from app.modules.identidad.service import enlazar_usuario
from app.modules.matricula import service
from app.modules.matricula.models import Matricula
from app.seed import datos
from app.seed.clerk import organizacion_raiz, personas_demo

pytestmark = pytest.mark.anyio


@pytest.fixture
async def cuentas(sesion_demo: AsyncSession) -> tuple[dict[str, str], dict[str, str]]:
    """Enlaza a Alejandra y al docente; devuelve sus claims."""
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    alejandra, villanueva = personas["estudiante"], personas["docente"]
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await sesion_demo.commit()
    return (
        {"sub": "user_a", "external_id": str(alejandra.id)},
        {"sub": "user_d", "external_id": str(villanueva.id)},
    )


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
            return await ac.get("/api/v1/estudiante/inicio")
    finally:
        app.dependency_overrides.clear()


async def test_clases_del_jueves_con_su_estado(cuentas: Any):
    r = await _inicio(cuentas[0])
    assert r.status_code == 200
    inicio = r.json()
    assert (inicio["fecha"], inicio["hora"], inicio["periodo"]) == (
        "2026-12-03",
        "11:20:00",
        "2026B",
    )
    assert [
        (c["curso"], c["tipo"], c["inicio"], c["grupo"], c["estado"])
        for c in inicio["clases"]
    ] == [
        ("Sistemas Digitales", "T", "08:00:00", None, "terminada"),
        ("Sistemas Digitales", "P", "09:40:00", None, "ahora"),
        ("Base de Datos III", "T", "13:50:00", None, "pendiente"),
        ("Base de Datos III", "L", "15:30:00", "90G", "pendiente"),
    ]
    assert inicio["clases"][1]["aula"] == "Aula 302"


async def test_matricula_deuda_y_siguiente(cuentas: Any):
    inicio = (await _inicio(cuentas[0])).json()
    assert inicio["matricula"] == {
        "numero": datos.NUMEROS_ALEJANDRA["2026B"],
        "estado": "completado",
        "cursos": 5,
        "plan": "Plan de estudios 2023",
    }
    assert inicio["deuda_pendiente"] is True
    assert inicio["siguiente"] == {
        "periodo": "2027A",
        "plazo_inicio": "2027-03-15",
        "plazo_fin": "2027-03-26",
        "estado": "borrador",
    }


async def test_domingo_sin_clases_con_matricula(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 6))
    inicio = (await _inicio(cuentas[0])).json()
    assert inicio["clases"] == []
    assert inicio["matricula"]["estado"] == "completado"


async def test_sin_periodo_en_curso(cuentas: Any, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 10))
    inicio = (await _inicio(cuentas[0])).json()
    assert (inicio["periodo"], inicio["matricula"], inicio["clases"]) == (
        None,
        None,
        [],
    )
    assert inicio["siguiente"]["periodo"] == "2027A"


@pytest.fixture
async def en_borrador(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
) -> AsyncIterator[None]:
    """La matrícula 2026B de Alejandra en borrador; al terminar, la devuelve."""
    original = await sesion_demo.scalar(
        select(Matricula.estado).where(Matricula.id == matricula_2026b_alejandra)
    )
    antes = update(Matricula).where(Matricula.id == matricula_2026b_alejandra)
    await sesion_demo.execute(antes.values(estado="borrador"))
    await sesion_demo.commit()
    yield
    await sesion_demo.execute(antes.values(estado=original))
    await sesion_demo.commit()


async def test_matricula_en_borrador_no_da_horario(cuentas: Any, en_borrador: None):
    inicio = (await _inicio(cuentas[0])).json()
    assert inicio["clases"] == []
    assert inicio["matricula"]["estado"] == "borrador"


async def test_permisos(cuentas: Any):
    assert (await _inicio(cuentas[1])).status_code == 403
    assert (await _inicio(None)).status_code == 401
