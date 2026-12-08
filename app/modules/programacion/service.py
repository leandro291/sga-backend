import logging
import os
import secrets
from typing import IO, Literal

from cloudinary.exceptions import Error as ErrorDeCloudinary
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import archivos
from app.core.fecha import ahora
from app.modules.auditoria import service as auditoria
from app.modules.identidad import service as identidad
from app.modules.programacion.exceptions import (
    ArchivoInvalido,
    MaterialDuplicado,
    SinPermiso,
    SubidaFallida,
)
from app.modules.programacion.models import Material, Seccion
from app.modules.programacion.schemas import MaterialSubido

TipoMaterial = Literal["silabo", "archivo"]

_log = logging.getLogger(__name__)

_TOPE_BYTES = 10_485_760  # 10 MB, igual que el CHECK de `material`
_FORMATOS: dict[TipoMaterial, set[str]] = {
    "silabo": {"pdf"},
    "archivo": {"pdf", "pptx", "docx", "xlsx", "zip"},
}
_FORMATO_NO_PERMITIDO: dict[TipoMaterial, str] = {
    "silabo": "Formato no permitido. Usa un archivo PDF.",
    "archivo": "Formato no permitido. Usa PDF, PPTX, DOCX, XLSX o ZIP.",
}
# Restricción de la BD que choca con cada tipo y su mensaje.
_DUPLICADO: dict[TipoMaterial, tuple[str, str]] = {
    "silabo": ("ix_material_silabo_unico", "La sección ya tiene sílabo."),
    "archivo": (
        "uq_material_seccion_id_semana_titulo",
        "Ya hay un material con ese título en esa semana.",
    ),
}


def _validar_archivo(tipo: TipoMaterial, nombre: str, archivo: IO[bytes]) -> str:
    """Devuelve el formato (la extensión en minúsculas); deja el archivo al inicio."""
    formato = nombre.rpartition(".")[2].lower() if "." in nombre else ""
    if formato not in _FORMATOS[tipo]:
        raise ArchivoInvalido(_FORMATO_NO_PERMITIDO[tipo])
    tamano = archivo.seek(0, os.SEEK_END)
    archivo.seek(0)
    if tamano == 0:
        raise ArchivoInvalido("El archivo está vacío.")
    if tamano > _TOPE_BYTES:
        raise ArchivoInvalido("El archivo pesa más de 10 MB.")
    # La extensión se falsifica: PDF empieza con %PDF-; PPTX, DOCX, XLSX y ZIP son ZIP.
    firma = b"%PDF-" if formato == "pdf" else b"PK\x03\x04"
    cabecera = archivo.read(len(firma))
    archivo.seek(0)
    if cabecera != firma:
        raise ArchivoInvalido(_FORMATO_NO_PERMITIDO[tipo])
    return formato


async def subir_material(
    session: AsyncSession,
    *,
    persona_id: int,
    seccion_id: int,
    tipo: TipoMaterial,
    semana: int | None,
    titulo: str | None,
    nombre: str,
    archivo: IO[bytes],
) -> MaterialSubido:
    """Valida, sube a Cloudinary y guarda solo los metadatos, con su auditoría.

    El sílabo ignora `semana` y `titulo`: va sin semana y se titula «Sílabo».
    """
    seccion = await session.get(Seccion, seccion_id)
    if seccion is None or seccion.docente_id != persona_id:
        raise SinPermiso
    if tipo == "silabo":
        semana, titulo = None, "Sílabo"
    else:
        titulo = (titulo or "").strip()
        if not titulo:
            raise ArchivoInvalido("Escribe un título.")
        if semana is None:
            raise ArchivoInvalido("Elige una semana.")
    formato = _validar_archivo(tipo, nombre, archivo)

    # Los duplicados se ven antes de subir: así casi nunca hay que borrar en Cloudinary.
    mismo = (
        Material.tipo == "silabo"
        if tipo == "silabo"
        else (Material.semana == semana) & (Material.titulo == titulo)
    )
    repetido = select(Material.id).where(Material.seccion_id == seccion_id, mismo)
    if await session.scalar(repetido) is not None:
        raise MaterialDuplicado(_DUPLICADO[tipo][1])

    try:
        subido = await archivos.subir(
            archivo, f"material/{secrets.token_hex(8)}.{formato}"
        )
    except ErrorDeCloudinary as e:
        raise SubidaFallida from e

    publicado_en = ahora()
    material = Material(
        seccion_id=seccion_id,
        semana=semana,
        tipo=tipo,
        titulo=titulo,
        cloudinary_asset_id=subido["asset_id"],
        cloudinary_public_id=subido["public_id"],
        cloudinary_resource_type=subido["resource_type"],
        cloudinary_version=subido["version"],
        formato=formato,
        bytes=subido["bytes"],
        publicado_en=publicado_en,
    )
    try:
        session.add(material)
        await session.flush()
        await auditoria.registrar(
            session,
            usuario_id=await identidad.usuario_id_de(session, persona_id),
            accion="crear",
            tabla=Material.__tablename__,
            registro_id=material.id,
            cambios={
                campo: {"antes": None, "despues": getattr(material, campo)}
                for campo in (
                    "tipo",
                    "semana",
                    "titulo",
                    "cloudinary_asset_id",
                    "bytes",
                )
            },
        )
        await session.commit()
    except SQLAlchemyError as e:
        await session.rollback()
        await _borrar_huerfano(subido["public_id"])
        restriccion, mensaje = _DUPLICADO[tipo]
        if isinstance(e, IntegrityError) and restriccion in str(e.orig):
            raise MaterialDuplicado(mensaje) from e  # entró otro igual a la vez
        raise

    return MaterialSubido(
        id=material.id,
        seccion_id=seccion_id,
        semana=semana,
        tipo=tipo,
        titulo=titulo,
        formato=formato,
        bytes=subido["bytes"],
        publicado_en=publicado_en,
        url=archivos.url_firmada(subido["public_id"]),
    )


async def _borrar_huerfano(public_id: str) -> None:
    try:
        await archivos.borrar(public_id)
    except ErrorDeCloudinary:
        _log.exception("Quedó un archivo huérfano en Cloudinary: %s", public_id)
