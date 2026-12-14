from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.evaluacion.models import Calificacion, Evaluacion
from app.modules.evaluacion.service import (
    _nota_de_unidad,
    _parcial,
    _promedio,
    alumnos_con_notas,
    promedios_finales,
    selector_de_secciones,
)
from app.modules.programacion.exceptions import SinPermiso
from app.modules.programacion.models import Seccion

pytestmark = pytest.mark.anyio

ALEJANDRA = "2415210318"


async def test_alejandra_en_isee504_02s_tiene_u1_u2_u3_y_promedio_8(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    notas = await alumnos_con_notas(
        sesion_demo, villanueva, secciones_2026b["ISEE504", "02S"]
    )
    alejandra = next(a for a in notas.alumnos if a.codigo == ALEJANDRA)
    assert [(u.numero, u.nota) for u in alejandra.unidades] == [
        (1, 13),
        (2, 8),
        (3, 12),
        (4, None),
    ]
    assert alejandra.promedio == 8  # (13 + 8 + 12 + 0) / 4 = 8,25


async def test_unidad_vigente_sin_publicar_se_muestra_y_cuenta(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    notas = await alumnos_con_notas(
        sesion_demo, villanueva, secciones_2026b["ISEE504", "02S"]
    )
    # Alvarado: 12, 14, 13 y U4 = 15 sin publicar; (12+14+13+15) / 4 = 13,5 sube a 14.
    alvarado = next(a for a in notas.alumnos if a.codigo == "2415210302")
    assert [u.nota for u in alvarado.unidades] == [12, 14, 13, 15]
    assert alvarado.promedio == 14
    # Parcial = media de los promedios de quienes lo tienen, a 1 decimal.
    promedios = [a.promedio for a in notas.alumnos if a.promedio is not None]
    assert len(promedios) == 22
    media = (Decimal(sum(promedios)) / 22).quantize(Decimal("0.1"), ROUND_HALF_UP)
    assert notas.promedio_parcial == float(media)


async def test_unidad_vencida_sin_publicar_queda_en_blanco_y_cuenta_cero(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    seccion = secciones_2026b["ISEE504", "02S"]
    # La U2 venció el 23-oct: se le quita la publicación y queda en blanco.
    await sesion_demo.execute(
        update(Evaluacion)
        .where(Evaluacion.seccion_id == seccion, Evaluacion.unidad_numero == 2)
        .values(publicada_en=None)
    )
    try:
        notas = await alumnos_con_notas(sesion_demo, villanueva, seccion)
    finally:
        await sesion_demo.rollback()
    alejandra = next(a for a in notas.alumnos if a.codigo == ALEJANDRA)
    assert [u.nota for u in alejandra.unidades] == [13, None, 12, None]
    assert alejandra.promedio == 6  # (13 + 0 + 12 + 0) / 4 = 6,25


async def test_promedio_pondera_con_los_pesos_de_la_formula(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    seccion = secciones_2026b["ISEE504", "02S"]
    pesos = update(Evaluacion).where(Evaluacion.seccion_id == seccion)
    await sesion_demo.execute(
        pesos.where(Evaluacion.unidad_numero.in_((1, 3))).values(peso=15)
    )
    await sesion_demo.execute(
        pesos.where(Evaluacion.unidad_numero.in_((2, 4))).values(peso=35)
    )
    try:
        notas = await alumnos_con_notas(sesion_demo, villanueva, seccion)
        # La U2 sin publicar queda en blanco: aporta 0 con su 35 %.
        await sesion_demo.execute(
            pesos.where(Evaluacion.unidad_numero == 2).values(publicada_en=None)
        )
        en_blanco = await alumnos_con_notas(sesion_demo, villanueva, seccion)
    finally:
        await sesion_demo.rollback()
    # (15·13 + 35·8 + 15·12) / 100 = 6,55; la media simple daría 8.
    assert next(a for a in notas.alumnos if a.codigo == ALEJANDRA).promedio == 7
    # (15·13 + 35·0 + 15·12) / 100 = 3,75; la media simple daría 6.
    assert next(a for a in en_blanco.alumnos if a.codigo == ALEJANDRA).promedio == 4


async def test_promedio_divide_entre_el_peso_total_y_lo_que_falta_vale_cero(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
    monkeypatch: pytest.MonkeyPatch,
):
    """EP y EF de 20 % en unidades incompletas y sin nada vencido ni publicado: un 15
    vale 3 y dos, 6, aunque la nota de su unidad siga en blanco."""
    seccion = secciones_2026b["ISEE504", "02S"]
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 8, 24))
    de_seccion = Evaluacion.seccion_id == seccion

    async def alejandra():
        notas = await alumnos_con_notas(sesion_demo, villanueva, seccion)
        return next(a for a in notas.alumnos if a.codigo == ALEJANDRA)

    try:
        await sesion_demo.execute(
            delete(Calificacion).where(
                Calificacion.evaluacion_id.in_(select(Evaluacion.id).where(de_seccion))
            )
        )
        await sesion_demo.execute(
            update(Evaluacion).where(de_seccion).values(peso=15, publicada_en=None)
        )
        ep, ef = (
            Evaluacion(seccion_id=seccion, codigo=c, nombre=c, peso=20, unidad_numero=u)
            for c, u in (("EP", 2), ("EF", 4))
        )
        sesion_demo.add_all([ep, ef])
        await sesion_demo.flush()
        antes = await alejandra()
        sesion_demo.add(
            Calificacion(evaluacion_id=ep.id, detalle_id=antes.detalle_id, nota=15)
        )
        await sesion_demo.flush()
        con_una = await alejandra()
        sesion_demo.add(
            Calificacion(evaluacion_id=ef.id, detalle_id=antes.detalle_id, nota=15)
        )
        await sesion_demo.flush()
        con_dos = await alejandra()
    finally:
        await sesion_demo.rollback()
    assert [antes.promedio, con_una.promedio, con_dos.promedio] == [None, 3, 6]
    assert {u.nota for u in con_dos.unidades} == {None}


def test_promedio_pondera_sin_redondeos_intermedios():
    # (15·14 + 35·8 + 15·14 + 35·14) / 100 = 11,9; la media simple daría 12,5.
    notas = [(15, 14), (35, 8), (15, 14), (35, 14)]
    assert _promedio([(p, Decimal(n)) for p, n in notas], 100) == 12


async def test_seccion_sin_alumnos_responde_vacio(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    modelo = await sesion_demo.get_one(Seccion, secciones_2026b["ISEE504", "02S"])
    vacia = Seccion(
        periodo_id=modelo.periodo_id,
        curso_id=modelo.curso_id,
        codigo="99S",
        docente_id=villanueva,
        cupo=10,
    )
    sesion_demo.add(vacia)
    await sesion_demo.flush()
    try:
        notas = await alumnos_con_notas(sesion_demo, villanueva, vacia.id)
    finally:
        await sesion_demo.rollback()
    assert (notas.promedio_parcial, notas.alumnos) == (None, [])


async def test_seccion_ajena_o_inexistente_es_sin_permiso(
    sesion_demo: AsyncSession, villanueva: int
):
    ajena = await sesion_demo.scalar(
        select(Seccion.id).where(Seccion.docente_id != villanueva).limit(1)
    )
    assert ajena is not None
    for seccion_id in (ajena, 999_999):
        with pytest.raises(SinPermiso):
            await alumnos_con_notas(sesion_demo, villanueva, seccion_id)


def test_nota_de_unidad_pondera_y_pide_todas_las_notas():
    evaluaciones = [(1, 15, True), (2, 20, True)]
    notas = {1: Decimal(10), 2: Decimal(16)}
    # (15·10 + 20·16) / 35 = 13,43
    assert _nota_de_unidad(evaluaciones, notas, vencida=True) == Decimal("13.43")
    assert _nota_de_unidad(evaluaciones, {1: Decimal(10)}, vencida=False) is None
    assert _nota_de_unidad([], {}, vencida=False) is None
    sin_publicar = [(1, 15, True), (2, 20, False)]
    assert _nota_de_unidad(sin_publicar, notas, vencida=True) is None
    assert _nota_de_unidad(sin_publicar, notas, vencida=False) == Decimal("13.43")


async def test_selector_lista_las_tres_secciones_con_alumnos_y_dias(
    sesion_demo: AsyncSession, villanueva: int
):
    selector = await selector_de_secciones(sesion_demo, villanueva)
    assert selector.periodo is not None
    assert selector.periodo.codigo == "2026B"
    assert [
        (s.curso_codigo, s.seccion, s.alumnos, s.dias) for s in selector.secciones
    ] == [
        ("ISEE302", "03S", 14, [5]),
        ("ISEE504", "01S", 22, [2, 3]),
        ("ISEE504", "02S", 22, [4]),
    ]
    assert selector.secciones[2].curso_nombre == "Sistemas Digitales"


async def test_selector_sin_periodo_en_curso_es_vacio(
    sesion_demo: AsyncSession, villanueva: int, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(settings, "fecha_demo", date(2027, 1, 15))
    selector = await selector_de_secciones(sesion_demo, villanueva)
    assert (selector.periodo, selector.secciones) == (None, [])


def test_promedio_y_parcial_redondean_la_mitad_hacia_arriba():
    # Mitades con piso par: el redondeo bancario daría 10 y 10,2.
    assert _promedio([(25, Decimal(10)), (25, Decimal(11))], 50) == 11
    assert _promedio([], 100) is None
    assert _parcial([10] * 15 + [11] * 5) == 10.3
    assert _parcial([]) is None


async def test_promedios_finales_da_el_mismo_promedio_que_la_lista_del_docente(
    sesion_demo: AsyncSession,
    villanueva: int,
    secciones_2026b: dict[tuple[str, str], int],
):
    seccion = secciones_2026b["ISEE504", "02S"]
    # La U2 vencida sin publicar queda en blanco y cuenta 0 (Alejandra: 6, no 8).
    await sesion_demo.execute(
        update(Evaluacion)
        .where(Evaluacion.seccion_id == seccion, Evaluacion.unidad_numero == 2)
        .values(publicada_en=None)
    )
    try:
        notas = await alumnos_con_notas(sesion_demo, villanueva, seccion)
        periodo = await sesion_demo.scalar(
            select(Seccion.periodo_id).where(Seccion.id == seccion)
        )
        assert periodo is not None
        finales = await promedios_finales(
            sesion_demo, periodo, {a.detalle_id: seccion for a in notas.alumnos}
        )
    finally:
        await sesion_demo.rollback()
    assert finales == {a.detalle_id: a.promedio for a in notas.alumnos}
    alejandra = next(a for a in notas.alumnos if a.codigo == ALEJANDRA)
    assert finales[alejandra.detalle_id] == 6
