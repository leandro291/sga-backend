import pytest
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.asistencia.models import Asistencia
from app.modules.asistencia.service import asistencia_de_seccion
from app.modules.matricula.service import alumnos_de_seccion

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
