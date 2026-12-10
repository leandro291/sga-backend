import time
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.programacion.models import Material

pytestmark = pytest.mark.anyio

ENLACE = {
    "tipo": "enlace",
    "semana": 2,
    "titulo": "Repositorio de la semana 2",
    "url": "https://example.com/semana-2",
}


async def _agregar(
    seccion_id: int, claims: dict[str, str] | None, datos: dict[str, Any] = ENLACE
) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.post(
                f"/api/v1/secciones/{seccion_id}/material/enlaces", json=datos
            )
    finally:
        app.dependency_overrides.clear()


async def test_enlace_y_grabacion_quedan_sin_columnas_de_cloudinary(
    sesion_demo: AsyncSession, escena: Any
):
    r = await _agregar(escena.suya, escena.docente)
    g = await _agregar(
        escena.suya,
        escena.docente,
        {**ENLACE, "tipo": "grabacion", "titulo": "Clase en vivo"},
    )

    assert (r.status_code, g.status_code) == (201, 201)
    cuerpo = r.json()
    assert (cuerpo["seccion_id"], cuerpo["semana"], cuerpo["tipo"]) == (
        escena.suya,
        2,
        "enlace",
    )
    assert (cuerpo["titulo"], cuerpo["url"]) == (ENLACE["titulo"], ENLACE["url"])
    assert g.json()["tipo"] == "grabacion"
    sin_archivo = await sesion_demo.scalar(
        select(func.count()).where(
            Material.id.in_((cuerpo["id"], g.json()["id"])),
            Material.cloudinary_asset_id.is_(None),
            Material.cloudinary_public_id.is_(None),
            Material.bytes.is_(None),
        )
    )
    assert sin_archivo == 2
    auditoria = await sesion_demo.scalar(
        select(Auditoria).where(
            Auditoria.tabla == "material", Auditoria.registro_id == cuerpo["id"]
        )
    )
    assert auditoria is not None
    assert auditoria.accion == "crear"
    assert auditoria.cambios["url"] == {"antes": None, "despues": ENLACE["url"]}


@pytest.mark.parametrize(
    ("cambio", "mensaje"),
    [
        ({"titulo": "   "}, "Escribe un título."),
        ({"titulo": "x" * 121}, "El título pasa de 120 caracteres."),
        ({"url": "example.com"}, "Escribe una dirección que empiece con https://"),
        (
            {"url": "ftp://example.com"},
            "Escribe una dirección que empiece con https://",
        ),
        (
            {"url": "https://localhost"},
            "Escribe una dirección que empiece con https://",
        ),
    ],
)
async def test_enlace_invalido_responde_422(
    escena: Any, cambio: dict[str, str], mensaje: str
):
    r = await _agregar(escena.suya, escena.docente, {**ENLACE, **cambio})
    assert r.status_code == 422
    assert r.json() == {"detail": mensaje}


async def test_url_larguisima_responde_422_sin_correr_el_regex(escena: Any):
    url = "https://" + "a." * 20_000 + "/x y"  # con el regex solo: ~15 s
    t0 = time.perf_counter()
    r = await _agregar(escena.suya, escena.docente, {**ENLACE, "url": url})
    assert r.status_code == 422
    assert r.json() == {"detail": "Escribe una dirección que empiece con https://"}
    assert time.perf_counter() - t0 < 1


async def test_titulo_repetido_en_la_semana_responde_409(escena: Any):
    assert (await _agregar(escena.suya, escena.docente)).status_code == 201
    r = await _agregar(escena.suya, escena.docente, {**ENLACE, "tipo": "grabacion"})
    assert r.status_code == 409
    assert r.json() == {"detail": "Ya hay un material con ese título en esa semana."}
    # El mismo título en otra semana sí entra.
    assert (
        await _agregar(escena.suya, escena.docente, {**ENLACE, "semana": 3})
    ).status_code == 201


async def test_seccion_ajena_estudiante_y_sin_token(escena: Any):
    assert (await _agregar(escena.ajena, escena.docente)).status_code == 403
    assert (await _agregar(escena.suya, escena.estudiante)).status_code == 403
    assert (await _agregar(escena.suya, None)).status_code == 401
