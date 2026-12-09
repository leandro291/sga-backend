from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

# pytest nunca usa la base de desarrollo: `sga` pasa a `sga_test`. Esto va antes de que
# se importe `app.core.db`, que crea el engine con la URL de `settings`.
_url = make_url(settings.database_url)
if not (_url.database or "").endswith("_test"):
    settings.database_url = _url.set(database=f"{_url.database}_test").render_as_string(
        hide_password=False
    )
settings.fecha_demo = date(2026, 12, 3)


@pytest.fixture(scope="session", autouse=True)
def base_de_pruebas() -> None:
    """Se niega a correr si el engine no apunta a una base `_test`; si sí, la migra."""
    from app.core.db import engine

    nombre = engine.url.database or ""
    if not nombre.endswith("_test"):
        pytest.exit(
            f"pytest exige una base _test y el engine apunta a «{nombre}»: "
            "algo importó app.core.db antes que el conftest.",
            returncode=2,
        )
    raiz = Path(__file__).parent.parent
    command.upgrade(Config(str(raiz / "alembic.ini")), "head")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def sesion_demo() -> AsyncIterator[AsyncSession]:
    """Sesión sobre el seed cargado (lo carga si falta), sin ningún `usuario`."""
    from app.core.db import engine, session_factory
    from app.modules.identidad.models import Usuario, UsuarioRol
    from app.modules.matricula.models import Estudiante
    from app.seed import datos, sembrar

    # Otros tests pueden dejar conexiones de un bucle ya cerrado: se descartan.
    await engine.dispose(close=False)
    async with session_factory() as session:
        alejandra = select(Estudiante).where(Estudiante.codigo == datos.ALEJANDRA)
        if await session.scalar(alejandra) is None:
            await sembrar(session)
        await session.execute(delete(UsuarioRol))
        await session.execute(delete(Usuario))
        await session.commit()
        yield session
    await engine.dispose()  # el siguiente test corre en otro bucle de eventos


@pytest.fixture
async def matricula_2026b_alejandra(sesion_demo: AsyncSession) -> int:
    """El `id` de la matrícula 2026B (completada) de Alejandra, en el seed."""
    from app.modules.matricula.models import Matricula
    from app.seed import datos

    numero = datos.NUMEROS_ALEJANDRA["2026B"]
    return (
        await sesion_demo.execute(
            select(Matricula.id).where(Matricula.numero == numero)
        )
    ).scalar_one()


@pytest.fixture
async def en_borrador(
    sesion_demo: AsyncSession, matricula_2026b_alejandra: int
) -> AsyncIterator[None]:
    """La matrícula 2026B de Alejandra en borrador; al terminar, la devuelve."""
    from app.modules.matricula.models import Matricula

    original = await sesion_demo.scalar(
        select(Matricula.estado).where(Matricula.id == matricula_2026b_alejandra)
    )
    antes = update(Matricula).where(Matricula.id == matricula_2026b_alejandra)
    await sesion_demo.execute(antes.values(estado="borrador"))
    await sesion_demo.commit()
    yield
    await sesion_demo.execute(antes.values(estado=original))
    await sesion_demo.commit()
