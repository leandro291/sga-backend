from datetime import time

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.asistencia.models import Asistencia
from app.modules.asistencia.service import asistencia_de_seccion, esta_inhabilitado
from app.modules.matricula.service import alumnos_de_seccion
from app.modules.planes_estudio.models import Curso
from app.modules.programacion import service as programacion
from app.modules.programacion.models import Grupo, Horario, Periodo, Seccion
from app.modules.programacion.service import bloques_del_alumno

pytestmark = pytest.mark.anyio

ALEJANDRA = "2415210318"


async def _pares(
    session: AsyncSession, seccion_id: int
) -> tuple[list[tuple[int, int | None]], int]:
    """Los `(detalle_id, grupo_id)` de la sección y el `detalle_id` de Alejandra."""
    alumnos = await alumnos_de_seccion(session, seccion_id)
    detalle = next((a.detalle_id for a in alumnos if a.codigo == ALEJANDRA), 0)
    return [(a.detalle_id, a.grupo_id) for a in alumnos], detalle


async def _marca(
    session: AsyncSession, detalle: int, horario: int, semana: int, estado: str
):
    await session.execute(
        update(Asistencia)
        .where(
            Asistencia.detalle_id == detalle,
            Asistencia.horario_id == horario,
            Asistencia.semana == semana,
        )
        .values(estado=estado)
    )


async def test_alejandra_en_isee504_02s_tiene_2_faltas_de_32_programadas(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    pares, detalle = await _pares(sesion_demo, seccion)
    r = await asistencia_de_seccion(sesion_demo, seccion, pares)
    assert r.alumnos[detalle].model_dump() == {
        "faltas": 2,  # semana 5, teoría y práctica
        "programadas": 32,
        "porcentaje": 94,  # 100 · 30/32 = 93,75
        "inhabilitado": False,
    }
    assert (r.clases_registradas, r.clases_programadas) == (27, 32)
    assert len(r.alumnos) == 22
    porcentajes = [a.porcentaje for a in r.alumnos.values()]
    assert r.asistencia_promedio == round(sum(porcentajes) / 22)


async def test_justificada_y_tardanza_no_suman_faltas(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    pares, detalle = await _pares(sesion_demo, seccion)
    await _marca(sesion_demo, detalle, 204, 3, "J")
    await _marca(sesion_demo, detalle, 205, 3, "T")
    try:
        r = await asistencia_de_seccion(sesion_demo, seccion, pares)
        assert r.alumnos[detalle].faltas == 2
        await _marca(sesion_demo, detalle, 204, 6, "F")
        r = await asistencia_de_seccion(sesion_demo, seccion, pares)
        assert r.alumnos[detalle].faltas == 3
    finally:
        await sesion_demo.rollback()


async def test_alumno_con_grupo_cuenta_los_bloques_de_su_grupo(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b[
        "ISEE302", "03S"
    ]  # 1 bloque de teoría y 1 grupo con 1 de laboratorio
    pares, _ = await _pares(sesion_demo, seccion)
    detalle, grupo = pares[0]
    assert grupo is not None
    con_grupo = await asistencia_de_seccion(sesion_demo, seccion, [(detalle, grupo)])
    sin_grupo = await asistencia_de_seccion(sesion_demo, seccion, [(detalle, None)])
    assert con_grupo.alumnos[detalle].programadas == 32
    assert sin_grupo.alumnos[detalle].programadas == 16
    assert con_grupo.clases_programadas == sin_grupo.clases_programadas == 32


async def test_sin_alumnos_el_resumen_va_en_cero(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    r = await asistencia_de_seccion(sesion_demo, secciones_2026b["ISEE504", "02S"], [])
    assert r.model_dump() == {
        "alumnos": {},
        "asistencia_promedio": 0,
        "clases_registradas": 0,
        "clases_programadas": 0,
    }


def test_el_borde_del_30_por_ciento_inhabilita_en_enteros():
    assert esta_inhabilitado(3, 10)  # justo 30 %
    assert not esta_inhabilitado(2, 10)
    assert esta_inhabilitado(10, 32)  # 31,25 %
    assert not esta_inhabilitado(9, 32)  # 28,1 %
    assert not esta_inhabilitado(
        0, 0
    )  # sin sesiones programadas no hay nada que faltar


async def test_superar_el_30_por_ciento_de_faltas_inhabilita_y_j_y_t_no_suman(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    seccion = secciones_2026b["ISEE504", "02S"]
    pares, detalle = await _pares(sesion_demo, seccion)

    async def inhabilitado() -> bool:
        r = await asistencia_de_seccion(sesion_demo, seccion, pares)
        return r.alumnos[detalle].inhabilitado

    try:
        for semana in range(1, 9):  # 2 faltas del seed + 7 nuevas = 9 de 32
            if semana != 5:
                await _marca(sesion_demo, detalle, 204, semana, "F")
        assert not await inhabilitado()  # 9 de 32 = 28,1 %
        await _marca(sesion_demo, detalle, 205, 3, "J")
        await _marca(sesion_demo, detalle, 205, 4, "T")
        assert not await inhabilitado()  # J y T no suman
        await _marca(sesion_demo, detalle, 205, 6, "F")
        assert await inhabilitado()  # 10 de 32 = 31,25 %
    finally:
        await sesion_demo.rollback()


async def test_las_clases_registradas_de_demo_dejan_una_pendiente_por_seccion(
    sesion_demo: AsyncSession, secciones_2026b: dict[tuple[str, str], int]
):
    registradas = {}
    for clave, seccion in secciones_2026b.items():
        pares, _ = await _pares(sesion_demo, seccion)
        r = await asistencia_de_seccion(sesion_demo, seccion, pares)
        registradas[clave] = (r.clases_registradas, r.clases_programadas)
    assert registradas == {
        ("ISEE504", "02S"): (27, 32),  # la práctica de las 9:40 aún no tiene marcas
        ("ISEE504", "01S"): (27, 32),  # 28 con marcas menos la última empezada
        ("ISEE302", "03S"): (25, 32),
    }


async def test_el_alumno_ve_los_bloques_de_su_seccion_y_de_su_grupo(
    sesion_demo: AsyncSession,
):
    seccion = await sesion_demo.scalar(  # ISEE502 01S 2026B: no es de Villanueva
        select(Seccion.id)
        .join(Curso, Curso.id == Seccion.curso_id)
        .join(Periodo, Periodo.id == Seccion.periodo_id)
        .where(Curso.codigo == "ISEE502", Seccion.codigo == "01S")
        .where(Periodo.codigo == "2026B")
    )
    assert seccion
    pares, detalle = await _pares(sesion_demo, seccion)
    (grupo,) = (g for d, g in pares if d == detalle)
    assert grupo is not None
    todos = await programacion.bloques_por_seccion(sesion_demo, seccion)
    aula = await sesion_demo.scalar(select(Horario.aula_id).limit(1))
    assert aula
    ajeno = Grupo(seccion_id=seccion, codigo="99P", cupo=5)
    sesion_demo.add(ajeno)
    await sesion_demo.flush()
    sesion_demo.add(
        Horario(
            grupo_id=ajeno.id,
            tipo="P",
            dia=2,
            hora_inicio=time(8),
            hora_fin=time(10),
            aula_id=aula,
        )
    )
    try:
        await sesion_demo.flush()
        suyos = await bloques_del_alumno(sesion_demo, seccion, grupo)
        assert [(b.tipo, b.grupo) for b in suyos if b.grupo is None] == [("T", None)]
        assert {b.grupo for b in suyos} == {None, "02P"}  # sin el 99P
        assert len(suyos) == 2  # la teoría y la práctica de su grupo
        sin_grupo = await bloques_del_alumno(sesion_demo, seccion, None)
        assert len(sin_grupo) == todos.seccion
    finally:
        await sesion_demo.rollback()
