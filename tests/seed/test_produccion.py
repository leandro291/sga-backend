import runpy
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Any

import cloudinary.uploader
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import Base, engine, session_factory
from app.seed import clerk, produccion, reales
from app.seed import cloudinary as seed_cloudinary
from tests.seed.test_seed import VIOLACIONES, ClerkFalso

pytestmark = pytest.mark.anyio

INICIO = date(2026, 11, 30)  # lunes; pytest fija «hoy» en 2026-12-03
CORREO = "{}@unac.edu.pe"


async def _vaciar(session: AsyncSession) -> None:
    tablas = ", ".join(t.name for t in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {tablas} RESTART IDENTITY CASCADE"))
    await session.commit()


@pytest.fixture
async def sesion() -> AsyncIterator[AsyncSession]:
    """Base vacía con el seed de producción cargado; al terminar queda vacía (la
    fixture `sesion_demo` vuelve a cargar el demo cuando otro test lo pide)."""
    await engine.dispose(close=False)  # conexiones de un bucle ya cerrado
    async with session_factory() as session:
        await _vaciar(session)
        await produccion.sembrar_produccion(session, INICIO)
        yield session
        await _vaciar(session)
    await engine.dispose()


@pytest.fixture
def clerk_falso(monkeypatch: pytest.MonkeyPatch) -> ClerkFalso:
    falso = ClerkFalso()
    monkeypatch.setattr(clerk, "Clerk", lambda **_: falso)
    monkeypatch.setattr(settings, "clerk_secret_key", "sk_test_falsa")
    monkeypatch.setattr(settings, "demo_password", "contraseña-de-prueba")
    return falso


async def _uno(sesion: AsyncSession, sql: str) -> Any:
    return (await sesion.execute(text(sql))).scalar_one()


def _csv(ruta: Path, correos: list[str]) -> Path:
    filas = [f"{c},Nombre,Paterno,Materno" for c in correos]
    ruta.write_text(
        "correo,nombres,apellido_paterno,apellido_materno\n" + "\n".join(filas)
    )
    return ruta


async def test_produccion_estado_limpio(sesion: AsyncSession):
    assert await _uno(sesion, "SELECT count(*) FROM estudiante") == 70
    assert await _uno(sesion, "SELECT count(*) FROM matricula") == 70
    assert await _uno(sesion, "SELECT count(*) FROM docente") == 4
    assert await _uno(sesion, "SELECT count(*) FROM seccion") == 7
    assert await _uno(sesion, "SELECT count(*) FROM unidad") == 28
    assert await _uno(sesion, "SELECT count(*) FROM concepto_pago") == 3
    assert await _uno(sesion, "SELECT codigo FROM periodo") == "2026B"
    codigos = "SELECT min(codigo) || max(codigo) FROM estudiante"
    assert await _uno(sesion, codigos) == "26152101012615210170"
    # Cada sección tiene 10 inscritos y cada estudiante, una sola sección.
    por_seccion = """
        SELECT count(*) FROM (
            SELECT seccion_id FROM detalle_matricula
            GROUP BY seccion_id HAVING count(*) = 10
        ) x
    """
    assert await _uno(sesion, por_seccion) == 7
    de_dos = """
        SELECT count(*) FROM (
            SELECT matricula_id FROM detalle_matricula
            GROUP BY matricula_id HAVING count(*) <> 1
        ) x
    """
    assert await _uno(sesion, de_dos) == 0
    for tabla in ("calificacion", "asistencia", "acta", "deuda"):
        assert await _uno(sesion, f"SELECT count(*) FROM {tabla}") == 0


async def test_produccion_sin_cruces(sesion: AsyncSession):
    for nombre in (
        "docente con dos clases a la vez",
        "aula con dos clases a la vez",
        "alumno con dos clases a la vez",
        "sección sobre su cupo",
        "grupo sobre su cupo",
        "matrícula con más créditos que el máximo del periodo",
    ):
        assert await _uno(sesion, VIOLACIONES[nombre]) == 0, nombre


async def test_produccion_no_vacia(sesion: AsyncSession):
    antes = await _uno(sesion, "SELECT count(*) FROM persona")
    with pytest.raises(SystemExit, match="ya tiene datos"):
        await produccion.sembrar_produccion(sesion, INICIO)
    assert await _uno(sesion, "SELECT count(*) FROM persona") == antes


async def test_produccion_se_niega_con_un_inicio_que_no_sirve(sesion: AsyncSession):
    await _vaciar(sesion)
    with pytest.raises(SystemExit, match="no es lunes"):
        await produccion.sembrar_produccion(sesion, date(2026, 12, 1))
    with pytest.raises(SystemExit, match="ya terminó"):
        await produccion.sembrar_produccion(sesion, date(2026, 1, 5))
    assert await _uno(sesion, "SELECT count(*) FROM persona") == 0


def test_demo_se_niega_en_produccion(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "entorno", "produccion")
    with pytest.raises(SystemExit, match="ENTORNO=produccion"):
        runpy.run_module("app.seed", run_name="__main__")


async def test_reales_idempotente(
    sesion: AsyncSession, clerk_falso: ClerkFalso, tmp_path: Path
):
    uno = _csv(tmp_path / "uno.csv", [CORREO.format("real1")])
    await reales.main(uno)
    await reales.main(uno)
    cuentas = {
        "SELECT count(*) FROM estudiante WHERE codigo = '2615210201'": 1,
        "SELECT count(*) FROM matricula": 71,
        "SELECT count(*) FROM detalle_matricula": 77,
        "SELECT count(*) FROM deuda": 1,
        "SELECT count(*) FROM usuario": 1,
        "SELECT count(*) FROM usuario_rol": 1,
    }
    for sql, esperado in cuentas.items():
        assert await _uno(sesion, sql) == esperado, sql
    assert len(clerk_falso.cuentas) == 1

    # Un ficticio con el correo de un real: se detiene todo.
    ficticio = await _uno(sesion, "SELECT correo FROM persona WHERE id = 5")
    with pytest.raises(SystemExit, match="ficticio"):
        await reales.main(_csv(tmp_path / "f.csv", [CORREO.format("otro"), ficticio]))
    assert await _uno(sesion, "SELECT count(*) FROM persona") == 75

    # 10 ficticios + 12 reales llenan el cupo de 22; el 13.º lo frena.
    doce = [CORREO.format(f"real{n}") for n in range(1, 13)]
    await reales.main(_csv(tmp_path / "doce.csv", doce))
    assert await _uno(sesion, "SELECT count(*) FROM matricula") == 82
    with pytest.raises(SystemExit, match="cupo"):
        await reales.main(_csv(tmp_path / "trece.csv", [CORREO.format("real13")]))
    assert await _uno(sesion, "SELECT count(*) FROM matricula") == 82


def test_reales_rechaza_otro_dominio(tmp_path: Path):
    with pytest.raises(SystemExit, match="@unac.edu.pe"):
        reales.leer(_csv(tmp_path / "x.csv", ["alguien@gmail.com"]))


async def test_docentes_con_cuenta_y_repetir_no_duplica(
    sesion: AsyncSession, clerk_falso: ClerkFalso
):
    await clerk.main(docentes=True)
    await clerk.main(docentes=True)
    usuarios = [f"{100000 + n}" for n in range(1, 5)]
    assert clerk_falso.escrituras == [
        (accion, usuario, "contraseña-de-prueba")
        for accion in ("crear", "actualizar")
        for usuario in usuarios
    ]
    assert await _uno(sesion, "SELECT count(*) FROM usuario") == 4


async def test_silabos_de_todas_las_secciones(
    sesion: AsyncSession, falso: Any, monkeypatch: pytest.MonkeyPatch
):
    def subir(archivo: Any, **opciones: Any) -> dict[str, Any]:
        # El `asset_id` es único en la BD: el falso devuelve uno por archivo.
        return {**falso.upload(archivo, **opciones), "asset_id": opciones["public_id"]}

    monkeypatch.setattr(cloudinary.uploader, "upload", subir)
    await seed_cloudinary.main(todas=True)
    await seed_cloudinary.main(todas=True)
    silabos = "SELECT count(DISTINCT seccion_id) FROM material WHERE tipo = 'silabo'"
    assert await _uno(sesion, silabos) == 7
    assert len(falso.subidas) == 7
    assert all(
        s["public_id"].startswith("material/produccion-silabo-") for s in falso.subidas
    )
