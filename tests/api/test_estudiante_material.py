from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import ahora
from app.main import app
from app.modules.matricula import service as matricula
from app.modules.programacion.models import Material

pytestmark = pytest.mark.anyio


async def _material(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/estudiante/material")
    finally:
        app.dependency_overrides.clear()


async def test_sus_cursos_con_docente_y_semanas(cuentas: Any):
    r = await _material(cuentas[0])
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["periodo"] == {
        "codigo": "2026B",
        "inicio": "2026-08-31",
        "fin": "2026-12-19",
    }
    assert cuerpo["semana_actual"] == 14
    secciones = cuerpo["secciones"]
    assert len(secciones) == 5  # solo las suyas: el periodo tiene muchas más
    codigos = [s["curso_codigo"] for s in secciones]
    assert codigos == sorted(codigos)
    assert all(len(s["semanas"]) == 16 for s in secciones)
    (digitales,) = (s for s in secciones if s["curso_codigo"] == "ISEE504")
    assert (digitales["seccion"], digitales["docente"]) == (
        "02S",
        "Dr. Jorge Villanueva",
    )
    assert digitales["semanas"][0]["tema"] == "Sistemas numéricos y códigos"
    assert [m["titulo"] for m in digitales["semanas"][0]["material"]] == [
        "Repositorio de ejemplos",
        "Grabación de la clase del 3 sep",
    ]


async def test_silabo_y_archivo_de_su_seccion_llevan_url_firmada(
    cuentas: Any, sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")
    antes = (await _material(cuentas[0])).json()["secciones"]
    seccion = antes[0]["id"]
    archivo = {
        "seccion_id": seccion,
        "cloudinary_resource_type": "raw",
        "cloudinary_version": 1,
        "bytes": 10,
        "formato": "pdf",
        "publicado_en": ahora(),
    }
    ids = await sesion_demo.scalars(
        insert(Material).returning(Material.id),
        [
            {
                **archivo,
                "tipo": "silabo",
                "semana": None,
                "titulo": "Sílabo",
                "cloudinary_asset_id": "e1",
                "cloudinary_public_id": "material/es.pdf",
            },
            {
                **archivo,
                "tipo": "archivo",
                "semana": 2,
                "titulo": "Guía del estudiante",
                "cloudinary_asset_id": "e2",
                "cloudinary_public_id": "material/eg.pdf",
            },
        ],
    )
    nuevos = list(ids)
    await sesion_demo.commit()
    try:
        r = await _material(cuentas[0])
    finally:
        await sesion_demo.execute(delete(Material).where(Material.id.in_(nuevos)))
        await sesion_demo.commit()
    primera = r.json()["secciones"][0]
    assert "/raw/authenticated/s--" in primera["silabo"]["url"]
    guia = primera["semanas"][1]["material"][-1]
    assert (guia["tipo"], guia["titulo"]) == ("archivo", "Guía del estudiante")
    assert "/raw/authenticated/s--" in guia["url"]


async def test_matricula_en_borrador_no_ve_ninguna_seccion(
    cuentas: Any, en_borrador: None
):
    cuerpo = (await _material(cuentas[0])).json()
    assert cuerpo["periodo"]["codigo"] == "2026B"
    assert cuerpo["secciones"] == []


async def test_sin_matricula_en_el_periodo_no_hay_secciones(
    cuentas: Any, sesion_demo: AsyncSession
):
    alejandra = int(cuentas[0]["external_id"])
    assert await matricula.secciones_matriculadas(sesion_demo, alejandra, 0) == []


async def test_sin_periodo_en_curso_responde_vacio(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 15))
    r = await _material(cuentas[0])
    assert r.status_code == 200
    assert r.json() == {"periodo": None, "semana_actual": None, "secciones": []}


async def test_docente_responde_403_y_sin_token_401(cuentas: Any):
    assert (await _material(cuentas[1])).status_code == 403
    assert (await _material(None)).status_code == 401
