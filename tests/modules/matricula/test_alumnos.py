import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.matricula.service import alumnos_de_seccion, contar_alumnos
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
    # La tabla del seed ya viene por apellido paterno (con tildes: Bendezú, Chávez).
    fijos = [c for c, *_ in datos.ALUMNOS_ISEE504_02S]
    assert [a.codigo for a in alumnos if a.codigo in fijos] == fijos
    assert await contar_alumnos(sesion_demo, [seccion]) == {seccion: len(alumnos)}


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
