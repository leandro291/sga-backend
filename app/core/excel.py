"""Excel (.xlsx) en memoria a partir de columnas y filas; no sabe nada del dominio."""

from collections.abc import Iterable, Sequence
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter


def generar_xlsx(
    hoja: str, columnas: Sequence[str], filas: Iterable[Sequence[object]]
) -> bytes:
    """Devuelve un .xlsx de una hoja: fila 1 = `columnas`; desde la 2, `filas`.

    El encabezado va en negrita y fijo. Los números quedan como números y `None` como
    celda vacía. Todo texto se guarda como texto, aunque empiece con «=»: así no se
    cuela una fórmula. Un nombre de hoja inválido (con «/», «:»…) lanza `ValueError`.
    """
    # ponytail: síncrona (decenas de filas, milisegundos); con miles de filas,
    # llamarla con asyncio.to_thread.
    libro = Workbook()
    ws = libro.active
    assert ws is not None  # un Workbook nuevo siempre trae una hoja activa
    ws.title = hoja
    negrita = Font(bold=True)
    for r, fila in enumerate([columnas, *filas], start=1):
        for c, valor in enumerate(fila, start=1):
            # Los stubs no aceptan `object`; openpyxl lanza ValueError si no sabe
            # escribir el tipo.
            celda = ws.cell(r, c, valor)  # pyright: ignore[reportCallIssue, reportArgumentType]
            if isinstance(valor, str):
                celda.data_type = "s"
            if r == 1:
                celda.font = negrita
    ws.freeze_panes = "A2"
    for i, valores in enumerate(ws.iter_cols(values_only=True), start=1):
        largo = max((len(str(v)) for v in valores if v is not None), default=0)
        ws.column_dimensions[get_column_letter(i)].width = largo + 2
    buffer = BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
