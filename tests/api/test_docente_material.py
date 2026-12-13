from datetime import date
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.core.fecha import ahora
from app.main import app
from app.modules.programacion.models import Material, Seccion

pytestmark = pytest.mark.anyio


async def _material(claims: dict[str, str] | None) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.get("/api/v1/docente/material")
    finally:
        app.dependency_overrides.clear()


async def test_secciones_semanas_material_y_unidades_del_seed(cuentas: Any):
    r = await _material(cuentas[1])
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["docente"] == "Dr. Jorge Villanueva"
    assert cuerpo["periodo"] == {
        "codigo": "2026B",
        "inicio": "2026-08-31",
        "fin": "2026-12-19",
    }
    secciones = cuerpo["secciones"]
    assert [(s["curso_codigo"], s["seccion"]) for s in secciones] == [
        ("ISEE302", "03S"),
        ("ISEE504", "01S"),
        ("ISEE504", "02S"),
    ]
    s = secciones[2]
    assert s["curso_nombre"] == "Sistemas Digitales"
    assert s["silabo"] is None
    assert [u["nombre"] for u in s["unidades"]] == [
        "Lógica combinacional básica",
        "Circuitos combinacionales",
        "Memorias y lógica programable",
        "Circuitos secuenciales",
    ]
    assert [w["numero"] for w in s["semanas"]] == list(range(1, 17))
    semana1 = s["semanas"][0]
    assert (semana1["desde"], semana1["hasta"]) == ("2026-08-31", "2026-09-05")
    assert semana1["tema"] == "Sistemas numéricos y códigos"
    assert [(m["tipo"], m["titulo"]) for m in semana1["material"]] == [
        ("enlace", "Repositorio de ejemplos"),
        ("grabacion", "Grabación de la clase del 3 sep"),
    ]
    assert s["semanas"][3]["tema"] is None  # la semana 4 no lleva tema
    assert secciones[0]["unidades"][0]["nombre"] == "Unidad 1"


async def test_semana_actual_sigue_a_la_fecha_de_hoy(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    assert (await _material(cuentas[1])).json()["semana_actual"] == 14
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 9, 1))
    assert (await _material(cuentas[1])).json()["semana_actual"] == 1


async def test_sin_periodo_en_curso_responde_vacio(
    cuentas: Any, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 15))
    r = await _material(cuentas[1])
    assert r.status_code == 200
    cuerpo = r.json()
    assert (cuerpo["periodo"], cuerpo["semana_actual"], cuerpo["secciones"]) == (
        None,
        None,
        [],
    )
    assert cuerpo["docente"] == "Dr. Jorge Villanueva"


async def test_estudiante_responde_403_y_sin_token_401(cuentas: Any):
    assert (await _material(cuentas[0])).status_code == 403
    assert (await _material(None)).status_code == 401


async def test_silabo_y_archivo_llevan_url_firmada(
    cuentas: Any, sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")
    suyas = select(func.min(Seccion.id)).where(
        Seccion.docente_id == int(cuentas[1]["external_id"])
    )
    seccion = await sesion_demo.scalar(suyas)
    archivo = {
        "seccion_id": seccion,
        "cloudinary_resource_type": "raw",
        "cloudinary_version": 1,
        "bytes": 10,
        "formato": "pdf",
        "publicado_en": ahora(),
    }
    await sesion_demo.execute(
        insert(Material),
        [
            {
                **archivo,
                "tipo": "silabo",
                "titulo": "Sílabo",
                "cloudinary_asset_id": "a1",
                "cloudinary_public_id": "material/s.pdf",
            },
            {
                **archivo,
                "tipo": "archivo",
                "semana": 2,
                "titulo": "Guía",
                "cloudinary_asset_id": "a2",
                "cloudinary_public_id": "material/g.pdf",
            },
        ],
    )
    await sesion_demo.commit()
    try:
        r = await _material(cuentas[1])
    finally:
        await sesion_demo.execute(
            delete(Material).where(Material.tipo.in_(("silabo", "archivo")))
        )
        await sesion_demo.commit()
    (primera,) = (s for s in r.json()["secciones"] if s["id"] == seccion)
    assert "/raw/authenticated/s--" in primera["silabo"]["url"]
    guia = primera["semanas"][1]["material"][0]
    assert (guia["tipo"], guia["titulo"], guia["formato"]) == ("archivo", "Guía", "pdf")
    assert "/raw/authenticated/s--" in guia["url"]
