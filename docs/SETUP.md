# SETUP · sga-backend

API del SGA en Python + FastAPI + PostgreSQL. La consume [sga-frontend](https://github.com/leandro291/sga-frontend).
La autenticación la hace Clerk: este servicio solo verifica el token, no guarda contraseñas.
Cómo está hecho: [ARCHITECTURE.md](ARCHITECTURE.md). Qué hace el sistema: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 1. Requisitos

| Herramienta | Versión | Nota |
|---|---|---|
| Python | 3.13 (fijado con `uv python pin`) | uv lo instala si falta |
| uv | la última estable | entorno, dependencias y comandos |
| Docker + Docker Compose | recientes | PostgreSQL local y, más adelante, la imagen con WeasyPrint |
| Git + GitHub CLI (`gh`) | recientes | ramas y PR |

## 2. Crear el proyecto (una sola vez)

```bash
uv init --app .            # dentro del repo clonado
uv python pin 3.13
uv add "fastapi[standard]"
```

`fastapi[standard]` incluye Uvicorn y el comando `fastapi`.

## 3. Dependencias

Se añaden cuando la primera feature las necesite (YAGNI). Lista decidida:

| Paquete | Para qué |
|---|---|
| `fastapi[standard]` | framework web, Uvicorn y CLI `fastapi dev` |
| `pydantic-settings` | configuración desde variables de entorno |
| `sqlalchemy[asyncio]` + `asyncpg` | ORM asíncrono sobre PostgreSQL |
| `alembic` | migraciones (plantilla async) |
| `clerk-backend-api` | verificar el token de sesión de Clerk |
| `weasyprint` + `jinja2` | PDF de constancias desde HTML |
| `segno` | código QR en SVG para las constancias |
| `xlsxwriter` | exportar horario y notas a Excel |
| dev: `pytest`, `httpx` | pruebas contra la app (con `AsyncClient`) |
| dev: `ruff`, `pyright`, `import-linter` | lint y formato, tipos, límites entre módulos |

Instalado hoy (esqueleto):

```bash
uv add pydantic-settings "sqlalchemy[asyncio]" asyncpg alembic
uv add --dev pytest httpx ruff pyright import-linter
```

Cuando se necesite (aún no instalado): `uv add clerk-backend-api` (Clerk), `uv add weasyprint jinja2 segno` (constancias)
y `uv add xlsxwriter` (Excel de horario y notas). El seed no usa Faker: solo `random` de la biblioteca estándar.

## 4. Arquitectura de carpetas

Módulos por dominio con dependencias solo hacia abajo (`main | seed` → `api` → `modules` → `core`). El árbol, los
módulos, sus reglas y los contratos de import-linter están en [ARCHITECTURE.md](ARCHITECTURE.md).

## 5. Ejemplo: cómo se construye un endpoint

`GET /api/v1/horarios/mio` en el módulo `programacion`.

```python
# app/modules/programacion/schemas.py
from pydantic import BaseModel

class ClaseOut(BaseModel):
    id: int
    curso: str
    dia: str
    inicio: str
```

```python
# app/modules/programacion/service.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .models import Horario

async def listar_horario(session: AsyncSession, persona_id: int) -> list[Horario]:
    stmt = select(Horario).where(Horario.persona_id == persona_id).order_by(Horario.dia, Horario.inicio)
    return list((await session.scalars(stmt)).all())
```

```python
# app/modules/programacion/router.py
from fastapi import APIRouter
from app.api.deps import SesionBD, UsuarioActual
from . import service
from .schemas import ClaseOut

router = APIRouter(prefix="/horarios", tags=["horarios"])

@router.get("/mio", response_model=list[ClaseOut])
async def mi_horario(session: SesionBD, usuario: UsuarioActual):
    return await service.listar_horario(session, usuario.persona_id)
```

```python
# app/api/router.py
from fastapi import APIRouter
from app.modules.programacion.router import router as programacion

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(programacion)
```

`SesionBD` y `UsuarioActual` son alias `Annotated[..., Depends(...)]` definidos en `app/api/deps.py`.

## 6. Configuración inicial

**`pyproject.toml`**

```toml
[tool.fastapi]
entrypoint = "app.main:app"

[tool.ruff.lint]
select = ["E", "F", "UP", "B", "SIM", "I", "ASYNC"]

[tool.pyright]
typeCheckingMode = "standard"
```

Los contratos de import-linter están en [ARCHITECTURE.md](ARCHITECTURE.md#4-import-linter).

**Base de datos** (`app/core/db.py`): `create_async_engine(settings.database_url)` y
`async_sessionmaker(engine, expire_on_commit=False)`; una sesión por petición entregada con `Depends`.
Las relaciones se cargan de forma explícita (`selectinload`): no hay carga perezosa en async.

**Migraciones**: `uv run alembic init -t async migrations`. El registro de todos los modelos va en `migrations/env.py`.

**`.env.example`** (se versiona; `.env` no):

```
DATABASE_URL=postgresql+asyncpg://sga:sga@localhost:5432/sga
CLERK_SECRET_KEY=
CLERK_JWT_KEY=
CLERK_AUTHORIZED_PARTIES=http://localhost:5173
CORS_ORIGINS=http://localhost:5173
FECHA_DEMO=2026-12-03
```

`FECHA_DEMO` es el día que la demo toma como «hoy» (el seed lo exige dentro de 2026B, del 31-08 al 19-12-2026). Vacía
o sin la línea, «hoy» es la fecha real de Lima. El código lee «hoy» solo con `hoy()` (`app/core/fecha.py`).

**Clerk**: `authenticate_request_async` con `jwt_key` (verifica sin red) y `authorized_parties`. El claim
`external_id` del token identifica a la persona en nuestra BD; si falta, `403`. Detalle en [ARCHITECTURE.md](ARCHITECTURE.md).

**CORS**: `CORSMiddleware` con los orígenes de `CORS_ORIGINS` (el servidor de Vite en desarrollo).

## 7. Comandos

| Comando | Qué hace |
|---|---|
| `docker compose up -d` | levanta PostgreSQL |
| `uv run fastapi dev` | API con recarga en http://localhost:8000 (docs en `/docs`) |
| `uv run alembic upgrade head` | aplica migraciones |
| `uv run python -m app.seed` | **vacía** la BD de `DATABASE_URL` (ya migrada) y la llena con datos ficticios, en una transacción; los `id` salen iguales cada vez; imprime las filas por tabla |
| `docker compose exec db createdb -U sga sga_test` | crea la base de pruebas, una sola vez |
| `uv run pytest` | pruebas sobre `sga_test` (la migra sola; no toca `sga`) |
| `uv run ruff check . && uv run ruff format --check .` | lint y formato |
| `uv run pyright` | tipos |
| `uv run lint-imports` | verifica los límites entre capas y módulos |

## 8. Pruebas

- Un test mínimo por comportamiento nuevo: el más pequeño que falla si la lógica se rompe.
- `httpx.AsyncClient` con `ASGITransport(app=app)` y `@pytest.mark.anyio`, contra PostgreSQL real.
- La autenticación se reemplaza en pruebas con `app.dependency_overrides`.
- pytest usa la base de `DATABASE_URL` con `_test` al final del nombre (`sga` → `sga_test`): `tests/conftest.py` cambia
  la URL antes de importar `app.core.db`, fija `FECHA_DEMO` en 2026-12-03 y migra a `head`. Si el engine no apunta a una
  base `_test`, pytest se detiene sin tocar nada. Las pruebas del seed lo corren por su cuenta, porque vacía toda la base.

```python
# tests/modules/programacion/test_router.py
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app

@pytest.mark.anyio
async def test_mi_horario_sin_token_responde_401():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/v1/horarios/mio")
    assert r.status_code == 401
```

## 9. Ramas, commits y CI

- `main` = producción, `develop` = desarrollo (por defecto). Cada cambio en `feature/<tema>` desde `develop`, PR a `develop`.
- Commits con Conventional Commits en español: `feat: agrega endpoint de horario`.
- CI (GitHub Actions): el workflow está en `.github/workflows/ci.yml`; en cada PR corre ruff (check y format --check), pyright, lint-imports, la migración arriba, abajo y arriba más `alembic check`, y pytest con un PostgreSQL de servicio cuya base se llama `sga_test` (`POSTGRES_DB` y `DATABASE_URL`).
- El flujo de trabajo con agentes (spec → developer → reviewer) está en `CLAUDE.md` de la carpeta `Proyecto-SGA`.
