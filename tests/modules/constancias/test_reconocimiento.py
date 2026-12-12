import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from weasyprint import HTML

from app.modules.auditoria.models import Auditoria
from app.modules.constancias.exceptions import SinReconocimiento
from app.modules.constancias.models import Documento
from app.modules.constancias.pdf import generar_pdf, renderizar
from app.modules.constancias.service import reconocimiento_pdf
from app.modules.evaluacion.schemas import Merito
from app.seed.datos import ALEJANDRA

pytestmark = pytest.mark.anyio


def _datos(puesto: int, *, empate: bool = False, nombre: str = "Alejandra Quispe"):
    return {
        "nombre": nombre,
        "codigo": "2415210318",
        "merito": Merito(
            puesto=puesto, total=44, promedio=14.4, ciclo=4, empate=empate
        ),
        "periodo": "2026A",
        "fecha": "11 de diciembre de 2026",
        "registro": f"OM-2026A-{puesto:03d}-2415210318",
    }


@pytest.mark.parametrize(
    ("puesto", "frase"),
    [(1, "primer puesto"), (2, "segundo puesto"), (3, "tercer puesto")],
)
def test_la_plantilla_dice_el_puesto_y_el_registro(puesto: int, frase: str):
    html = renderizar("reconocimiento.html", **_datos(puesto))
    assert frase in html
    assert f"OM-2026A-{puesto:03d}-2415210318" in html
    assert f"{puesto}.º de 44" in html
    assert "(compartido)" not in html
    assert "Escanee" not in html
    assert (
        "Sistema de Gestión Académica" not in html
    )  # sin la cabecera de la constancia


def test_con_empate_dice_compartido():
    html = renderizar("reconocimiento.html", **_datos(2, empate=True))
    assert "segundo puesto (compartido)" in html


def test_la_cabecera_de_la_constancia_sigue_en_la_base():
    assert "Sistema de Gestión Académica" in renderizar("base.html")


async def test_el_pdf_es_de_una_sola_hoja_aun_con_un_nombre_de_45_letras():
    datos = _datos(3, empate=True, nombre="Ñ" * 45)
    assert (await generar_pdf("reconocimiento.html", **datos)).startswith(b"%PDF-")
    documento = HTML(string=renderizar("reconocimiento.html", **datos)).render()
    assert len(documento.pages) == 1


async def test_el_podio_de_alejandra_da_el_pdf_con_su_registro_y_fecha(
    sesion_demo: AsyncSession, cuentas, monkeypatch: pytest.MonkeyPatch
):
    pedidos: list[dict] = []

    async def falso(_plantilla: str, **datos) -> bytes:
        pedidos.append(datos)
        return b"%PDF-"

    monkeypatch.setattr("app.modules.constancias.service.generar_pdf", falso)
    persona = int(cuentas[0]["external_id"])
    for periodo, puesto in (("2026A", 2), ("2025A", 3)):
        pdf, nombre = await reconocimiento_pdf(sesion_demo, persona, periodo)
        assert (pdf, nombre) == (b"%PDF-", f"Reconocimiento_{periodo}.pdf")
        assert pedidos[-1]["registro"] == f"OM-{periodo}-{puesto:03d}-{ALEJANDRA}"
        assert pedidos[-1]["fecha"] == "3 de diciembre de 2026"  # hoy() de las pruebas


@pytest.mark.parametrize("periodo", ["2025B", "2024B", "2026B", "2099Z"])
async def test_sin_podio_no_hay_reconocimiento(
    sesion_demo: AsyncSession, cuentas, periodo: str
):
    with pytest.raises(SinReconocimiento):
        await reconocimiento_pdf(sesion_demo, int(cuentas[0]["external_id"]), periodo)


async def test_un_docente_no_tiene_reconocimiento(sesion_demo: AsyncSession, cuentas):
    with pytest.raises(SinReconocimiento):
        await reconocimiento_pdf(sesion_demo, int(cuentas[1]["external_id"]), "2026A")


async def test_no_escribe_documento_ni_auditoria(sesion_demo: AsyncSession, cuentas):
    antes = (
        await sesion_demo.scalar(select(func.count()).select_from(Documento)),
        await sesion_demo.scalar(select(func.count()).select_from(Auditoria)),
    )
    await reconocimiento_pdf(sesion_demo, int(cuentas[0]["external_id"]), "2026A")
    await (
        sesion_demo.rollback()
    )  # lo que no se confirmó no cuenta: se mira lo ya escrito
    despues = (
        await sesion_demo.scalar(select(func.count()).select_from(Documento)),
        await sesion_demo.scalar(select(func.count()).select_from(Auditoria)),
    )
    assert despues == antes
