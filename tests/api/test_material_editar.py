from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.fecha import ahora
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.programacion.models import Material

pytestmark = pytest.mark.anyio

PRIVADO = {"resource_type": "raw", "type": "authenticated"}


async def _material(session: AsyncSession, seccion_id: int, **campos: Any) -> int:
    """Inserta un material de la semana 5 y devuelve su `id`."""
    fila = {
        "seccion_id": seccion_id,
        "semana": 5,
        "tipo": "enlace",
        "titulo": "Material",
        "url": "https://example.com/m",
        "publicado_en": ahora(),
        **campos,
    }
    nuevo = await session.scalar(insert(Material).values(fila).returning(Material.id))
    await session.commit()
    assert nuevo
    return nuevo


async def _archivo(session: AsyncSession, seccion_id: int, **campos: Any) -> int:
    return await _material(
        session,
        seccion_id,
        **{
            "tipo": "archivo",
            "url": None,
            "cloudinary_asset_id": "f" * 32,
            "cloudinary_public_id": "material/guia.pdf",
            "cloudinary_resource_type": "raw",
            "cloudinary_version": 1,
            "formato": "pdf",
            "bytes": 10,
            **campos,
        },
    )


async def _pedir(
    metodo: str,
    material_id: int,
    claims: dict[str, str] | None,
    json: dict[str, str] | None = None,
) -> Response:
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            return await ac.request(
                metodo, f"/api/v1/material/{material_id}", json=json
            )
    finally:
        app.dependency_overrides.clear()


async def _titulo(session: AsyncSession, material_id: int) -> str | None:
    session.expire_all()
    return await session.scalar(
        select(Material.titulo).where(Material.id == material_id)
    )


async def test_renombrar_cambia_el_titulo_y_audita(
    sesion_demo: AsyncSession, escena: Any
):
    id_ = await _material(sesion_demo, escena.suya)
    r = await _pedir("PATCH", id_, escena.docente, {"titulo": "  Nuevo título "})

    assert r.status_code == 200
    assert r.json() == {"id": id_, "titulo": "Nuevo título"}
    assert await _titulo(sesion_demo, id_) == "Nuevo título"
    auditoria = await sesion_demo.scalar(
        select(Auditoria).where(
            Auditoria.tabla == "material",
            Auditoria.registro_id == id_,
            Auditoria.accion == "actualizar",
        )
    )
    assert auditoria is not None
    assert auditoria.cambios == {
        "titulo": {"antes": "Material", "despues": "Nuevo título"}
    }


async def test_renombrar_con_titulo_vacio_o_repetido(
    sesion_demo: AsyncSession, escena: Any
):
    id_ = await _material(sesion_demo, escena.suya)
    await _material(sesion_demo, escena.suya, titulo="Otro")

    vacio = await _pedir("PATCH", id_, escena.docente, {"titulo": " "})
    repetido = await _pedir("PATCH", id_, escena.docente, {"titulo": "Otro"})

    assert (vacio.status_code, vacio.json()["detail"]) == (422, "Escribe un título.")
    assert repetido.status_code == 409
    assert await _titulo(sesion_demo, id_) == "Material"


async def test_quitar_enlace_no_llama_a_cloudinary(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    id_ = await _material(sesion_demo, escena.suya)
    r = await _pedir("DELETE", id_, escena.docente)

    assert r.status_code == 204
    assert await _titulo(sesion_demo, id_) is None
    assert falso.borrados == []
    eliminado = await sesion_demo.scalar(
        select(func.count()).where(
            Auditoria.tabla == "material",
            Auditoria.registro_id == id_,
            Auditoria.accion == "eliminar",
        )
    )
    assert eliminado == 1


async def test_quitar_archivo_borra_en_cloudinary_y_audita(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    id_ = await _archivo(sesion_demo, escena.suya)
    r = await _pedir("DELETE", id_, escena.docente)

    assert r.status_code == 204
    assert falso.borrados == [("material/guia.pdf", PRIVADO)]
    auditoria = await sesion_demo.scalar(
        select(Auditoria).where(
            Auditoria.registro_id == id_, Auditoria.accion == "eliminar"
        )
    )
    assert auditoria is not None
    assert auditoria.cambios["cloudinary_asset_id"] == {
        "antes": "f" * 32,
        "despues": None,
    }


async def test_el_silabo_no_se_renombra_ni_se_quita(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    id_ = await _archivo(sesion_demo, escena.suya, tipo="silabo", semana=None)
    renombrar = await _pedir("PATCH", id_, escena.docente, {"titulo": "Otro"})
    quitar = await _pedir("DELETE", id_, escena.docente)

    assert (renombrar.status_code, renombrar.json()) == (
        422,
        {"detail": "El sílabo no se renombra."},
    )
    assert (quitar.status_code, quitar.json()) == (
        422,
        {"detail": "El sílabo no se quita; reemplázalo."},
    )
    assert falso.borrados == []
    assert await _titulo(sesion_demo, id_) == "Material"


async def test_material_ajeno_inexistente_estudiante_y_sin_token(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    ajeno = await _material(sesion_demo, escena.ajena)
    suyo = await _material(sesion_demo, escena.suya, titulo="Suyo")
    cambio = {"titulo": "Cambiado"}

    for r in (
        await _pedir("PATCH", ajeno, escena.docente, cambio),
        await _pedir("DELETE", ajeno, escena.docente),
        await _pedir("DELETE", 999_999_999, escena.docente),
        await _pedir("PATCH", suyo, escena.estudiante, cambio),
    ):
        assert r.status_code == 403
    assert (await _pedir("DELETE", suyo, None)).status_code == 401
    assert await _titulo(sesion_demo, ajeno) == "Material"
    assert await _titulo(sesion_demo, suyo) == "Suyo"
    assert falso.borrados == []
