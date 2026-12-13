from typing import Any

import cloudinary.uploader
import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.programacion import service as programacion
from app.modules.programacion.models import Material
from app.seed.cloudinary import _pdf, subir_silabos

pytestmark = pytest.mark.anyio


async def test_deja_tres_silabos_y_repetir_no_crea_mas(
    sesion_demo: AsyncSession,
    villanueva: int,
    falso: Any,
    monkeypatch: pytest.MonkeyPatch,
):
    def subir(archivo: Any, **opciones: Any) -> dict[str, Any]:
        # El `asset_id` es único en la BD: el falso devuelve uno por archivo.
        return {**falso.upload(archivo, **opciones), "asset_id": opciones["public_id"]}

    monkeypatch.setattr(cloudinary.uploader, "upload", subir)
    silabos = select(Material.cloudinary_public_id).where(Material.tipo == "silabo")
    await sesion_demo.execute(delete(Material).where(Material.tipo == "silabo"))
    await sesion_demo.commit()
    actual = await programacion.periodo_actual(sesion_demo)
    assert actual is not None
    suyas = await programacion.secciones_del_docente(sesion_demo, villanueva, actual.id)
    try:
        primera = await subir_silabos(sesion_demo, suyas)
        segunda = await subir_silabos(sesion_demo, suyas)
        guardados = set(await sesion_demo.scalars(silabos))
    finally:
        await sesion_demo.execute(delete(Material).where(Material.tipo == "silabo"))
        await sesion_demo.commit()

    esperados = {
        "material/silabo-ISEE302-03S.pdf",
        "material/silabo-ISEE504-01S.pdf",
        "material/silabo-ISEE504-02S.pdf",
    }
    assert set(primera) == esperados == guardados
    assert segunda == []
    assert len(falso.subidas) == 3


def test_el_pdf_de_demo_es_un_pdf():
    pdf = _pdf("Silabo")
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
