from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.auditoria.models import Auditoria
from app.modules.evaluacion.calificaciones import calificaciones_del_estudiante
from app.modules.evaluacion.formula import CATALOGO
from app.modules.evaluacion.models import Acta, Calificacion, Evaluacion
from app.modules.evaluacion.schemas import CursoCalificado
from app.modules.evaluacion.service import alumnos_con_notas
from app.modules.matricula.models import DetalleMatricula, Estudiante, Matricula
from app.modules.planes_estudio.models import Curso
from app.modules.programacion.models import Periodo, Seccion
from app.seed import datos

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
async def _sin_cambios(sesion_demo: AsyncSession) -> AsyncIterator[None]:
    """Las pruebas escriben sin `commit` (el servicio lee con la misma sesión) y al
    terminar todo vuelve atrás."""
    yield
    await sesion_demo.rollback()


async def _alejandra(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
        )
        or 0
    )


async def _isee504(
    session: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
) -> tuple[int, CursoCalificado]:
    """El `id` de ISEE504 02S y su curso en las calificaciones de Alejandra."""
    resultado = await calificaciones_del_estudiante(session, await _alejandra(session))
    (curso,) = [
        c
        for c in resultado.periodos[0].cursos
        if (c.codigo, c.seccion) == ("ISEE504", "02S")
    ]
    return secciones_2026b["ISEE504", "02S"], curso


async def _detalle(session: AsyncSession, seccion: int) -> int:
    """El `detalle_id` de Alejandra en esa sección."""
    return (
        await session.execute(
            select(DetalleMatricula.id)
            .join(Matricula, Matricula.id == DetalleMatricula.matricula_id)
            .where(
                DetalleMatricula.seccion_id == seccion,
                Matricula.estudiante_id == await _alejandra(session),
            )
        )
    ).scalar_one()


async def _evaluaciones(session: AsyncSession, seccion: int, unidad: int) -> list[int]:
    return list(
        await session.scalars(
            select(Evaluacion.id).where(
                Evaluacion.seccion_id == seccion, Evaluacion.unidad_numero == unidad
            )
        )
    )


async def test_unidad_a_medias_muestra_la_nota_suelta_y_el_promedio_pero_no_la_unidad(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    detalle = await _detalle(sesion_demo, seccion)
    (p1u4,) = await _evaluaciones(sesion_demo, seccion, 4)
    sesion_demo.add_all(
        [
            Evaluacion(
                seccion_id=seccion,
                codigo="EF",
                nombre="Examen final",
                peso=25,
                unidad_numero=4,
            ),
            Calificacion(evaluacion_id=p1u4, detalle_id=detalle, nota=Decimal(18)),
        ]
    )
    await sesion_demo.flush()
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert {e.codigo: e.nota for e in curso.evaluaciones if e.unidad == 4} == {
        "P1U4": 18,
        "EF": None,
    }
    assert (curso.unidades[3].nota, curso.unidades[3].vencida) == (None, False)
    # Cuentan las cuatro notas puestas sobre los 125 de peso: 25 · 51 / 125 = 10,2.
    assert curso.promedio == 10


async def test_unidades_completas_y_vigente(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    resultado = await calificaciones_del_estudiante(
        sesion_demo, await _alejandra(sesion_demo)
    )
    actual = resultado.periodos[0]
    assert (actual.periodo, actual.estado) == ("2026B", "en_curso")
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert [(u.numero, u.nota, u.vencida) for u in curso.unidades] == [
        (1, 13, True),
        (2, 8, True),
        (3, 12, True),
        (4, None, False),
    ]
    assert curso.unidades[3].limite == date(2026, 12, 18)
    assert [e.nota for e in curso.evaluaciones] == [13, 8, 12, None]
    assert curso.promedio == 8  # (13 + 8 + 12) / 4 = 8,25: la U4 aún no cuenta
    assert [e.codigo for e in curso.evaluaciones] == [
        c for c in CATALOGO if c in {e.codigo for e in curso.evaluaciones}
    ]
    assert sum(e.peso for e in curso.evaluaciones) == 100
    assert [c.codigo for c in actual.cursos] == sorted(c.codigo for c in actual.cursos)


async def test_vencida_sin_nota_cuenta_cero(
    sesion_demo: AsyncSession,
    secciones_2026b: dict[tuple[str, str], int],
    monkeypatch: pytest.MonkeyPatch,
):
    seccion = secciones_2026b["ISEE504", "02S"]
    await sesion_demo.execute(
        delete(Calificacion).where(
            Calificacion.evaluacion_id.in_(
                await _evaluaciones(sesion_demo, seccion, 2)
            ),
            Calificacion.detalle_id == await _detalle(sesion_demo, seccion),
        )
    )
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    u2 = curso.unidades[1]
    assert (u2.nota, u2.vencida) == (None, True)
    assert curso.promedio == 6  # U2 vencida cuenta 0; la U4 aún no: 25 / 4 = 6,25

    # Con la U4 vencida y sin nota también cuenta 0: mismo 6,25.
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert [u.nota for u in curso.unidades] == [13, None, 12, None]
    assert curso.promedio == 6


@pytest.mark.parametrize(("u4", "promedio"), [(11, 11), (9, 11), (8, 10)])
async def test_promedio_con_las_cuatro_completas_y_borde_de_11(
    sesion_demo: AsyncSession,
    secciones_2026b: dict[tuple[str, str], int],
    u4: int,
    promedio: int,
):
    seccion = secciones_2026b["ISEE504", "02S"]
    detalle = await _detalle(sesion_demo, seccion)
    for evaluacion in await _evaluaciones(sesion_demo, seccion, 4):
        sesion_demo.add(
            Calificacion(evaluacion_id=evaluacion, detalle_id=detalle, nota=Decimal(u4))
        )
    await sesion_demo.flush()
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert curso.unidades[3].nota == u4
    # (13 + 8 + 12 + U4) / 4, mitad hacia arriba: 33 + 9 = 42 / 4 = 10,5 sube a 11.
    assert curso.promedio == promedio


async def test_una_sola_nota_cuenta_sobre_el_peso_de_todo_el_curso(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    detalle = await _detalle(sesion_demo, seccion)
    await sesion_demo.execute(
        delete(Calificacion).where(
            Calificacion.evaluacion_id.in_(
                select(Evaluacion.id).where(Evaluacion.seccion_id == seccion)
            )
        )
    )
    await sesion_demo.execute(
        delete(Evaluacion).where(Evaluacion.seccion_id == seccion)
    )
    examen = Evaluacion(
        seccion_id=seccion, codigo="P1U4", nombre="Práctica", peso=20, unidad_numero=4
    )
    sesion_demo.add_all(
        [
            examen,
            Evaluacion(
                seccion_id=seccion,
                codigo="EF",
                nombre="Final",
                peso=80,
                unidad_numero=4,
            ),
        ]
    )
    await sesion_demo.flush()
    sesion_demo.add(Calificacion(evaluacion_id=examen.id, detalle_id=detalle, nota=15))
    await sesion_demo.flush()
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert curso.unidades[3].nota is None
    assert curso.promedio == 3  # 15 · 20 / 100


async def test_periodo_pasado_da_el_promedio_del_docente(sesion_demo: AsyncSession):
    actas = select(func.count()).select_from(Acta)
    antes = await sesion_demo.scalar(actas)
    resultado = await calificaciones_del_estudiante(
        sesion_demo, await _alejandra(sesion_demo)
    )
    assert await sesion_demo.scalar(actas) == antes  # solo lee: no crea actas
    assert not sesion_demo.new
    pasado = next(p for p in resultado.periodos if p.periodo == "2026A")
    assert pasado.estado == "finalizado"
    assert pasado.cursos
    for curso in pasado.cursos:
        assert all(u.vencida and u.nota is not None for u in curso.unidades)
        assert curso.promedio == datos.NOTAS_FINALES_ALEJANDRA[curso.codigo]
    # El mismo promedio que ve el docente de la sección.
    curso = pasado.cursos[0]
    seccion, docente = (
        await sesion_demo.execute(
            select(Seccion.id, Seccion.docente_id)
            .join(Curso, Curso.id == Seccion.curso_id)
            .join(Periodo, Periodo.id == Seccion.periodo_id)
            .where(
                Periodo.codigo == "2026A",
                Curso.codigo == curso.codigo,
                Seccion.codigo == curso.seccion,
            )
        )
    ).one()
    notas = await alumnos_con_notas(sesion_demo, docente, seccion)
    suya = next(a for a in notas.alumnos if a.codigo == datos.ALEJANDRA)
    assert suya.promedio == curso.promedio


async def test_leer_vencido_no_crea_actas_ni_auditoria(
    sesion_demo: AsyncSession, monkeypatch: pytest.MonkeyPatch
):
    """Con la U4 de 2026B vencida, cerrar las actas sí escribiría; leer no."""
    monkeypatch.setattr(settings, "fecha_demo", date(2026, 12, 19))
    cuentas = select(
        select(func.count()).select_from(Acta).scalar_subquery(),
        select(func.count()).select_from(Auditoria).scalar_subquery(),
    )
    antes = (await sesion_demo.execute(cuentas)).one()
    await calificaciones_del_estudiante(sesion_demo, await _alejandra(sesion_demo))
    assert (await sesion_demo.execute(cuentas)).one() == antes
    assert not (sesion_demo.new or sesion_demo.dirty)


async def test_sin_matricula_completada_o_sin_evaluaciones(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    alejandra = await _alejandra(sesion_demo)
    # 2027A es un borrador y, además, aún no empieza.
    todos = await calificaciones_del_estudiante(sesion_demo, alejandra)
    assert "2027A" not in {p.periodo for p in todos.periodos}
    # Un borrador de 2026B no da notas.
    await sesion_demo.execute(
        update(Matricula)
        .where(Matricula.numero == datos.NUMEROS_ALEJANDRA["2026B"])
        .values(estado="borrador")
    )
    sin_2026b = await calificaciones_del_estudiante(sesion_demo, alejandra)
    assert "2026B" not in {p.periodo for p in sin_2026b.periodos}
    # Un curso sin evaluaciones sale sin notas ni promedio.
    await sesion_demo.rollback()
    seccion = secciones_2026b["ISEE504", "02S"]
    await sesion_demo.execute(
        delete(Calificacion).where(
            Calificacion.evaluacion_id.in_(
                select(Evaluacion.id).where(Evaluacion.seccion_id == seccion)
            )
        )
    )
    await sesion_demo.execute(
        delete(Evaluacion).where(Evaluacion.seccion_id == seccion)
    )
    _, curso = await _isee504(sesion_demo, secciones_2026b)
    assert curso.evaluaciones == []
    assert {u.nota for u in curso.unidades} == {None}
    assert curso.promedio is None
