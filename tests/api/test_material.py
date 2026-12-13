from typing import Any

import cloudinary.exceptions
import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.identidad.models import Usuario
from app.modules.programacion.models import Material

pytestmark = pytest.mark.anyio

PDF = b"%PDF-1.7 material ficticio"
ARCHIVO = {"tipo": "archivo", "semana": "3", "titulo": "Guía de la semana 3"}


async def _subir(
    seccion_id: int,
    claims: dict[str, str] | None,
    datos: dict[str, str] = ARCHIVO,
    nombre: str = "guia.pdf",
    contenido: bytes = PDF,
) -> Response:
    """POST multipart; con `claims`, el token se reemplaza por ellos (sin Clerk)."""
    if claims is not None:
        app.dependency_overrides[claims_del_token] = lambda: claims
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as ac:
            return await ac.post(
                f"/api/v1/secciones/{seccion_id}/material",
                data=datos,
                files={"archivo": (nombre, contenido)},
            )
    finally:
        app.dependency_overrides.clear()


async def _filas(session: AsyncSession) -> int:
    contar = (
        select(func.count())
        .select_from(Material)
        .where(Material.cloudinary_public_id.is_not(None))
    )
    return await session.scalar(contar) or 0


async def test_subir_pdf_guarda_solo_metadatos(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    r = await _subir(escena.suya, escena.docente)

    assert r.status_code == 201
    cuerpo = r.json()
    assert (cuerpo["semana"], cuerpo["tipo"], cuerpo["formato"]) == (
        3,
        "archivo",
        "pdf",
    )
    assert "/raw/authenticated/s--" in cuerpo["url"]
    assert not any(clave.startswith("cloudinary") for clave in cuerpo)
    (opciones,) = falso.subidas
    assert (opciones["resource_type"], opciones["type"]) == ("raw", "authenticated")
    fila = (
        await sesion_demo.execute(
            select(
                Material.cloudinary_asset_id,
                Material.cloudinary_public_id,
                Material.cloudinary_resource_type,
                Material.cloudinary_version,
                Material.formato,
                Material.bytes,
                Material.url,
            ).where(Material.id == cuerpo["id"])
        )
    ).one()
    resultado = falso.RESULTADO
    assert tuple(fila) == (
        resultado["asset_id"],
        opciones["public_id"],
        "raw",
        resultado["version"],
        "pdf",
        resultado["bytes"],
        None,
    )


async def test_subir_registra_auditoria(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    r = await _subir(escena.suya, escena.docente)
    auditoria = await sesion_demo.scalar(
        select(Auditoria).where(
            Auditoria.tabla == "material", Auditoria.registro_id == r.json()["id"]
        )
    )
    assert auditoria is not None
    assert auditoria.accion == "crear"
    villanueva = await sesion_demo.scalar(
        select(Usuario.id).where(
            Usuario.persona_id == int(escena.docente["external_id"])
        )
    )
    assert villanueva is not None
    assert auditoria.usuario_id == villanueva
    assert auditoria.cambios["titulo"] == {"antes": None, "despues": ARCHIVO["titulo"]}


async def test_silabo_sin_semana(escena: Any, falso: Any):
    r = await _subir(escena.suya, escena.docente, {"tipo": "silabo"}, "silabo.pdf")
    assert r.status_code == 201
    assert (r.json()["semana"], r.json()["titulo"]) == (None, "Sílabo")


async def test_segundo_silabo_reemplaza_al_anterior(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    silabo = {"tipo": "silabo"}
    primero = await _subir(escena.suya, escena.docente, silabo, "silabo.pdf")
    falso.RESULTADO = {**falso.RESULTADO, "asset_id": "b" * 32}
    segundo = await _subir(escena.suya, escena.docente, silabo, "silabo.pdf")

    assert (primero.status_code, segundo.status_code) == (201, 201)
    assert segundo.json()["id"] == primero.json()["id"]  # misma fila
    filas = (
        await sesion_demo.execute(
            select(Material.cloudinary_asset_id, Material.cloudinary_public_id).where(
                Material.seccion_id == escena.suya, Material.tipo == "silabo"
            )
        )
    ).all()
    assert filas == [("b" * 32, falso.subidas[1]["public_id"])]
    privado = {"resource_type": "raw", "type": "authenticated"}
    assert falso.borrados == [(falso.subidas[0]["public_id"], privado)]
    auditoria = await sesion_demo.scalar(
        select(Auditoria).where(
            Auditoria.tabla == "material",
            Auditoria.registro_id == primero.json()["id"],
            Auditoria.accion == "actualizar",
        )
    )
    assert auditoria is not None
    assert auditoria.cambios["cloudinary_asset_id"]["despues"] == "b" * 32


NO_PERMITIDO = "Formato no permitido. Usa PDF, PPTX, DOCX, XLSX o ZIP."


@pytest.mark.parametrize(
    ("nombre", "contenido", "mensaje"),
    [
        ("virus.exe", b"MZ", NO_PERMITIDO),
        ("falso.pdf", b"no soy un PDF", NO_PERMITIDO),
        ("vacio.pdf", b"", "El archivo está vacío."),
        ("grande.pdf", PDF.ljust(10_485_761, b"0"), "El archivo pesa más de 10 MB."),
    ],
)
async def test_archivo_invalido_responde_422_sin_subir(
    escena: Any,
    falso: Any,
    nombre: str,
    contenido: bytes,
    mensaje: str,
):
    r = await _subir(escena.suya, escena.docente, ARCHIVO, nombre, contenido)
    assert r.status_code == 422
    assert r.json() == {"detail": mensaje}
    assert falso.subidas == []


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [
        ({"tipo": "archivo", "semana": "3"}, "Escribe un título."),
        ({"tipo": "archivo", "semana": "3", "titulo": "   "}, "Escribe un título."),
        ({"tipo": "archivo", "titulo": "Guía"}, "Elige una semana."),
    ],
)
async def test_archivo_sin_titulo_o_semana_responde_422(
    escena: Any, falso: Any, datos: dict[str, str], mensaje: str
):
    r = await _subir(escena.suya, escena.docente, datos)
    assert r.status_code == 422
    assert r.json() == {"detail": mensaje}
    assert falso.subidas == []


async def test_sin_token_responde_401(escena: Any):
    r = await _subir(escena.suya, None)
    assert r.status_code == 401


async def test_estudiante_o_seccion_ajena_responde_403(escena: Any, falso: Any):
    for r in (
        await _subir(escena.suya, escena.estudiante),
        await _subir(escena.ajena, escena.docente),
    ):
        assert r.status_code == 403
    assert falso.subidas == []


async def test_falla_cloudinary_responde_502_sin_fila(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    falso.error = cloudinary.exceptions.Error("sin conexión")
    r = await _subir(escena.suya, escena.docente)
    assert r.status_code == 502
    assert r.json() == {"detail": "No se pudo subir el archivo. Inténtalo de nuevo."}
    assert await _filas(sesion_demo) == 0


async def test_falla_la_bd_tras_subir_borra_el_archivo(
    sesion_demo: AsyncSession, escena: Any, falso: Any
):
    assert (await _subir(escena.suya, escena.docente)).status_code == 201
    # El falso repite el `asset_id`: el UNIQUE de la BD rechaza la segunda fila.
    otra = {**ARCHIVO, "titulo": "Otra guía"}
    r = await _subir(escena.suya, escena.docente, otra)
    assert r.status_code == 500
    privado = {"resource_type": "raw", "type": "authenticated"}
    assert falso.borrados == [(falso.subidas[1]["public_id"], privado)]
    assert await _filas(sesion_demo) == 1
