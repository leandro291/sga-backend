from io import BytesIO

from openpyxl import load_workbook

from app.core.excel import generar_xlsx

COLUMNAS = ["Código", "Apellidos y nombres", "Promedio"]
FILAS = [
    ["2026100001", "Quispe Ñahui, Alejandra", 17],
    ["2026100002", "Peña Ríos, José", None],
]


def _hoja(datos: bytes):
    ws = load_workbook(BytesIO(datos)).active
    assert ws is not None
    return ws


def test_el_archivo_abre_con_la_hoja_y_las_columnas_esperadas():
    ws = _hoja(generar_xlsx("Notas", COLUMNAS, FILAS))
    assert ws.title == "Notas"
    assert list(next(ws.iter_rows(max_row=1, values_only=True))) == COLUMNAS
    assert all(celda.font.bold for celda in ws[1])
    assert ws.freeze_panes == "A2"


def test_los_datos_quedan_en_orden_y_con_su_tipo():
    ws = _hoja(generar_xlsx("Notas", COLUMNAS, FILAS))
    assert [list(f) for f in ws.iter_rows(min_row=2, values_only=True)] == FILAS
    assert ws["C2"].data_type == "n"


def test_un_texto_con_igual_no_se_vuelve_formula():
    ws = _hoja(generar_xlsx("Notas", ["Dato"], [["=1+1"]]))
    assert ws["A2"].value == "=1+1"
    assert ws["A2"].data_type == "s"
