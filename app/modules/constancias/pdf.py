import asyncio

import segno
from jinja2 import Environment, PackageLoader, select_autoescape
from weasyprint import HTML

from app.core.config import settings

_plantillas = Environment(
    loader=PackageLoader("app.modules.constancias"), autoescape=select_autoescape()
)


def qr_svg(codigo: str) -> str:
    """QR en SVG hacia la página pública de verificación del documento."""
    url = f"{settings.verificar_url_base}/{codigo}"
    return segno.make_qr(url).svg_inline(scale=4)


async def generar_pdf(plantilla: str, **datos: object) -> bytes:
    """El PDF de la plantilla con esos datos; WeasyPrint bloquea: va en otro hilo."""
    html = _plantillas.get_template(plantilla).render(**datos)
    pdf = await asyncio.to_thread(lambda: HTML(string=html).write_pdf())
    assert pdf is not None  # sin destino, `write_pdf` devuelve los bytes
    return pdf
