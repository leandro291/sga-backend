import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identidad.models import Persona
from app.modules.matricula.models import Estudiante, Matricula
from app.modules.matricula.service import (
    alumnos_de_seccion,
    contar_alumnos,
    cursadas_del_ciclo,
    detalles_matriculados,
    periodos_del_estudiante,
)
from app.seed import datos

pytestmark = pytest.mark.anyio


async def test_alumnos_de_isee504_02s_con_codigo_nombre_y_orden(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    alumnos = await alumnos_de_seccion(sesion_demo, seccion)
    por_codigo = {a.codigo: a for a in alumnos}
    assert por_codigo["2415210318"].nombre == "Quispe Huamán, Alejandra"
    assert por_codigo["2415210318"].grupo_id is None
    # La tabla del seed ya viene por apellido paterno.
    fijos = [c for c, *_ in datos.ALUMNOS_ISEE504_02S]
    assert [a.codigo for a in alumnos if a.codigo in fijos] == fijos
    assert await contar_alumnos(sesion_demo, [seccion]) == {seccion: len(alumnos)}


async def test_el_orden_no_toma_en_cuenta_las_tildes(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    # Alvarado pasa a «Álvarez»: con tilde, «Á» (U+00C1) iría después de «Z».
    persona = (
        select(Estudiante.persona_id).where(Estudiante.codigo == "2415210302")
    ).scalar_subquery()
    fila = update(Persona).where(Persona.id == persona)
    await sesion_demo.execute(fila.values(apellido_paterno="Álvarez"))
    await sesion_demo.commit()
    try:
        alumnos = await alumnos_de_seccion(
            sesion_demo, secciones_2026b["ISEE504", "02S"]
        )
        assert alumnos[0].codigo == "2415210302"
        assert alumnos[0].nombre.startswith("Álvarez ")
    finally:
        await sesion_demo.execute(fila.values(apellido_paterno="Alvarado"))
        await sesion_demo.commit()


@pytest.mark.usefixtures("en_borrador")
async def test_un_borrador_no_entra_ni_cuenta(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    alumnos = await alumnos_de_seccion(sesion_demo, seccion)
    assert "2415210318" not in {a.codigo for a in alumnos}
    assert await contar_alumnos(sesion_demo, [seccion, 999_999]) == {
        seccion: len(alumnos),
        999_999: 0,
    }


async def test_alumno_con_grupo_trae_su_grupo(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    alumnos = await alumnos_de_seccion(sesion_demo, secciones_2026b["ISEE302", "03S"])
    assert alumnos
    assert all(a.grupo_id is not None for a in alumnos)


async def test_periodos_del_estudiante_y_cursadas_del_ciclo(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    m = await sesion_demo.get_one(Matricula, matricula_2026b_alejandra)
    periodos = dict(await periodos_del_estudiante(sesion_demo, m.estudiante_id))
    borradores = set(
        await sesion_demo.scalars(
            select(Matricula.periodo_id).where(
                Matricula.estudiante_id == m.estudiante_id,
                Matricula.estado == "borrador",
            )
        )
    )
    assert periodos[m.periodo_id] == m.ciclo
    assert borradores and not borradores & periodos.keys()  # 2027A no sale
    cursadas = await cursadas_del_ciclo(sesion_demo, m.periodo_id, m.ciclo)
    assert m.estudiante_id in {e for e, _, _ in cursadas}
    assert await cursadas_del_ciclo(sesion_demo, m.periodo_id, 99) == []


@pytest.mark.usefixtures("en_borrador")
async def test_un_borrador_no_sale_de_periodos_ni_de_cursadas(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
):
    m = await sesion_demo.get_one(Matricula, matricula_2026b_alejandra)
    await sesion_demo.refresh(m)
    assert m.periodo_id not in dict(
        await periodos_del_estudiante(sesion_demo, m.estudiante_id)
    )
    cursadas = await cursadas_del_ciclo(sesion_demo, m.periodo_id, m.ciclo)
    assert m.estudiante_id not in {e for e, _, _ in cursadas}


async def test_detalles_matriculados_son_de_cada_alumno(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    alejandra = (
        await sesion_demo.execute(
            select(Estudiante.persona_id).where(Estudiante.codigo == datos.ALEJANDRA)
        )
    ).scalar_one()
    otro = (
        await sesion_demo.execute(
            select(Estudiante.persona_id).where(Estudiante.codigo == "2415210302")
        )
    ).scalar_one()
    periodo = (
        await sesion_demo.execute(
            select(Matricula.periodo_id).where(
                Matricula.numero == datos.NUMEROS_ALEJANDRA["2026B"]
            )
        )
    ).scalar_one()
    detalles = await detalles_matriculados(sesion_demo, alejandra, periodo)
    assert secciones_2026b["ISEE504", "02S"] in detalles
    de_otro = await detalles_matriculados(sesion_demo, otro, periodo)
    assert {d for d, _ in detalles.values()}.isdisjoint(d for d, _ in de_otro.values())
    assert await detalles_matriculados(sesion_demo, alejandra, 999_999) == {}
    # Su matrícula 2027A es un borrador.
    borrador = (
        await sesion_demo.execute(
            select(Matricula.periodo_id).where(
                Matricula.numero == datos.NUMEROS_ALEJANDRA["2027A"]
            )
        )
    ).scalar_one()
    assert await detalles_matriculados(sesion_demo, alejandra, borrador) == {}
