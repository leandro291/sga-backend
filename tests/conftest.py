from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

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
