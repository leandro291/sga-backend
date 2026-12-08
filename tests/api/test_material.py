from collections.abc import AsyncIterator
from typing import IO, Any, NamedTuple

import cloudinary.exceptions
import cloudinary.uploader
import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import claims_del_token
from app.core.config import settings
from app.main import app
from app.modules.auditoria.models import Auditoria
from app.modules.identidad.models import Usuario
from app.modules.identidad.service import enlazar_usuario
from app.modules.programacion.models import Material, Seccion
from app.seed.clerk import organizacion_raiz, personas_demo

pytestmark = pytest.mark.anyio

PDF = b"%PDF-1.7 material ficticio"
ARCHIVO = {"tipo": "archivo", "semana": "3", "titulo": "Guía de la semana 3"}
_SUBIDOS = Material.tipo.in_(("silabo", "archivo"))


class CloudinaryFalso:
    """Reemplaza `upload` y `destroy`: anota sus argumentos y no usa la red."""

    RESULTADO = {
        "asset_id": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4",
        "resource_type": "raw",
        "version": 1765000000,
        "bytes": 1234,
    }

    def __init__(self) -> None:
        self.subidas: list[dict[str, Any]] = []
        self.borrados: list[tuple[str, dict[str, Any]]] = []
        self.error: Exception | None = None

    def upload(self, archivo: IO[bytes], **opciones: Any) -> dict[str, Any]:
        if self.error:
            raise self.error
        self.subidas.append(opciones)
        return {**self.RESULTADO, "public_id": opciones["public_id"]}

    def destroy(self, public_id: str, **opciones: Any) -> dict[str, str]:
        self.borrados.append((public_id, opciones))
        return {"result": "ok"}


@pytest.fixture
def falso(monkeypatch: pytest.MonkeyPatch) -> CloudinaryFalso:
    falso = CloudinaryFalso()
    monkeypatch.setattr(settings, "cloudinary_cloud_name", "demo")
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "secreto")
    monkeypatch.setattr(cloudinary.uploader, "upload", falso.upload)
    monkeypatch.setattr(cloudinary.uploader, "destroy", falso.destroy)
    return falso


class Escena(NamedTuple):
    suya: int
    ajena: int
    docente: dict[str, str]
    estudiante: dict[str, str]


@pytest.fixture
async def escena(sesion_demo: AsyncSession) -> AsyncIterator[Escena]:
    """Villanueva (docente) y Alejandra enlazados; una sección suya y una ajena."""
    personas = await personas_demo(sesion_demo)
    raiz = await organizacion_raiz(sesion_demo)
    villanueva, alejandra = personas["docente"], personas["estudiante"]
    await enlazar_usuario(sesion_demo, villanueva.id, "user_d", "docente", raiz)
    await enlazar_usuario(sesion_demo, alejandra.id, "user_a", "estudiante", raiz)
    await sesion_demo.execute(delete(Material).where(_SUBIDOS))
    await sesion_demo.commit()
    primera = select(func.min(Seccion.id))
    suya = await sesion_demo.scalar(primera.where(Seccion.docente_id == villanueva.id))
    ajena = await sesion_demo.scalar(primera.where(Seccion.docente_id != villanueva.id))
    assert suya and ajena
    yield Escena(
        suya,
        ajena,
        {"sub": "user_d", "external_id": str(villanueva.id)},
        {"sub": "user_a", "external_id": str(alejandra.id)},
    )
    await sesion_demo.execute(delete(Material).where(_SUBIDOS))
    await sesion_demo.commit()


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
    contar = select(func.count()).select_from(Material).where(_SUBIDOS)
    return await session.scalar(contar) or 0


async def test_subir_pdf_guarda_solo_metadatos(
    sesion_demo: AsyncSession, escena: Escena, falso: CloudinaryFalso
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
    resultado = CloudinaryFalso.RESULTADO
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
    sesion_demo: AsyncSession, escena: Escena, falso: CloudinaryFalso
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


async def test_silabo_sin_semana_y_solo_uno(escena: Escena, falso: CloudinaryFalso):
    silabo = {"tipo": "silabo"}
    r = await _subir(escena.suya, escena.docente, silabo, "silabo.pdf")
    assert r.status_code == 201
    assert (r.json()["semana"], r.json()["titulo"]) == (None, "Sílabo")

    r = await _subir(escena.suya, escena.docente, silabo, "silabo.pdf")
    assert r.status_code == 409
    assert r.json() == {"detail": "La sección ya tiene sílabo."}
    assert len(falso.subidas) == 1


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
    escena: Escena,
    falso: CloudinaryFalso,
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
    escena: Escena, falso: CloudinaryFalso, datos: dict[str, str], mensaje: str
):
    r = await _subir(escena.suya, escena.docente, datos)
    assert r.status_code == 422
    assert r.json() == {"detail": mensaje}
    assert falso.subidas == []


async def test_sin_token_responde_401(escena: Escena):
    r = await _subir(escena.suya, None)
    assert r.status_code == 401


async def test_estudiante_o_seccion_ajena_responde_403(
    escena: Escena, falso: CloudinaryFalso
):
    for r in (
        await _subir(escena.suya, escena.estudiante),
        await _subir(escena.ajena, escena.docente),
    ):
        assert r.status_code == 403
    assert falso.subidas == []


async def test_falla_cloudinary_responde_502_sin_fila(
    sesion_demo: AsyncSession, escena: Escena, falso: CloudinaryFalso
):
    falso.error = cloudinary.exceptions.Error("sin conexión")
    r = await _subir(escena.suya, escena.docente)
    assert r.status_code == 502
    assert r.json() == {"detail": "No se pudo subir el archivo. Inténtalo de nuevo."}
    assert await _filas(sesion_demo) == 0


async def test_falla_la_bd_tras_subir_borra_el_archivo(
    sesion_demo: AsyncSession, escena: Escena, falso: CloudinaryFalso
):
    assert (await _subir(escena.suya, escena.docente)).status_code == 201
    # El falso repite el `asset_id`: el UNIQUE de la BD rechaza la segunda fila.
    otra = {**ARCHIVO, "titulo": "Otra guía"}
    r = await _subir(escena.suya, escena.docente, otra)
    assert r.status_code == 500
    privado = {"resource_type": "raw", "type": "authenticated"}
    assert falso.borrados == [(falso.subidas[1]["public_id"], privado)]
    assert await _filas(sesion_demo) == 1
