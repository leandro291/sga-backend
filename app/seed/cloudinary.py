"""Sílabos de demo: `uv run python -m app.seed.cloudinary`.

Sube un PDF ficticio como sílabo de las secciones de 2026B del Dr. Villanueva (las tres
del lienzo), con un `public_id` fijo: `material/silabo-<curso>-<sección>.pdf`. Salta las
que ya tienen sílabo, así que se puede repetir. Hay que repetirlo tras cada `app.seed`
(vacía la BD, no Cloudinary). No entra en `app.seed` ni en pytest: usa la red.

Con `--todas` sube, en cambio, el de todas las secciones del periodo en curso que no
lo tienen (seed de producción): `material/produccion-silabo-<curso>-<sección>.pdf`.
"""

import argparse
import asyncio
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import archivos
from app.core.db import engine, session_factory
from app.core.fecha import ahora
from app.modules.planes_estudio import service as planes_estudio
from app.modules.programacion import service as programacion
from app.modules.programacion.models import Material, Seccion
from app.modules.programacion.schemas import SeccionDictada
from app.seed.clerk import personas_demo


def _pdf(texto: str) -> bytes:
    """Un PDF de una página con ese texto (Helvetica), con su tabla de referencias."""
    flujo = f"BT /F1 24 Tf 72 720 Td ({texto}) Tj ET"
    objetos = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        " /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(flujo)} >>\nstream\n{flujo}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = b"%PDF-1.4\n"
    desplazamientos = []
    for n, objeto in enumerate(objetos, 1):
        desplazamientos.append(len(pdf))
        pdf += f"{n} 0 obj\n{objeto}\nendobj\n".encode("latin-1")
    xref = len(pdf)
    pdf += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    pdf += b"".join(f"{d:010d} 00000 n \n".encode() for d in desplazamientos)
    pdf += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n".encode()
    return pdf + f"startxref\n{xref}\n%%EOF\n".encode()


async def subir_silabos(
    session: AsyncSession, secciones: list[SeccionDictada], prefijo: str = "silabo"
) -> list[str]:
    """Sube el sílabo de las secciones que no lo tienen; devuelve los `public_id`."""
    codigos = await planes_estudio.codigos_de_cursos(
        session, [s.curso_id for s in secciones]
    )
    subidos = []
    for s in sorted(secciones, key=lambda s: (codigos[s.curso_id], s.codigo)):
        tiene = select(Material.id).where(
            Material.seccion_id == s.id, Material.tipo == "silabo"
        )
        if await session.scalar(tiene) is not None:
            continue
        curso = codigos[s.curso_id]
        public_id = f"material/{prefijo}-{curso}-{s.codigo}.pdf"
        pdf = _pdf(f"Silabo ficticio {curso} {s.codigo}")
        subido = await archivos.subir(BytesIO(pdf), public_id)
        session.add(
            Material(
                seccion_id=s.id,
                tipo="silabo",
                titulo="Sílabo",
                cloudinary_asset_id=subido["asset_id"],
                cloudinary_public_id=subido["public_id"],
                cloudinary_resource_type=subido["resource_type"],
                cloudinary_version=subido["version"],
                formato="pdf",
                bytes=subido["bytes"],
                publicado_en=ahora(),
            )
        )
        subidos.append(public_id)
    await session.commit()
    return subidos


async def main(todas: bool = False) -> None:
    try:
        async with session_factory() as session:
            actual = await programacion.periodo_actual(session)
            if actual is None:
                raise SystemExit("Hoy no hay un periodo en curso: no se subió nada.")
            if todas:
                ids = await session.scalars(
                    select(Seccion.id).where(Seccion.periodo_id == actual.id)
                )
                secciones = await programacion.secciones_por_id(session, list(ids))
                subidos = await subir_silabos(session, secciones, "produccion-silabo")
            else:
                villanueva = (await personas_demo(session))["docente"]
                secciones = await programacion.secciones_del_docente(
                    session, villanueva.id, actual.id
                )
                subidos = await subir_silabos(session, secciones)
    finally:
        await engine.dispose()
    for public_id in subidos:
        print(f"Sílabo subido: {public_id}")
    print(f"{len(subidos)} sílabos subidos.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--todas", action="store_true", help="todas las secciones")
    asyncio.run(main(parser.parse_args().todas))
