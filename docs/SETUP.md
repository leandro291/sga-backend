# SETUP · sga-backend

API del SGA en Python + FastAPI + PostgreSQL. La consume [sga-frontend](https://github.com/leandro291/sga-frontend).
La autenticación la hace Clerk: este servicio solo verifica el token, no guarda contraseñas.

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
| `xlsxwriter` | exportar reportes a Excel |
| `faker` | datos ficticios del seed |
| dev: `pytest`, `httpx` | pruebas contra la app (con `AsyncClient`) |
| dev: `ruff`, `pyright`, `import-linter` | lint y formato, tipos, límites entre módulos |

```bash
uv add pydantic-settings "sqlalchemy[asyncio]" asyncpg alembic clerk-backend-api
uv add --dev pytest httpx ruff pyright import-linter
```

## 4. Arquitectura de carpetas

Módulos por dominio con dependencias solo hacia abajo (equivalente al flujo unidireccional del front).

```
sga-backend/
├── pyproject.toml           # uv, Ruff, pyright, import-linter, entrypoint de fastapi
├── alembic.ini
├── migrations/              # plantilla async de Alembic; aquí se registran todos los modelos
├── docker-compose.yml       # PostgreSQL local
├── app/
│   ├── main.py              # crea la app (lifespan, CORS, routers)
│   ├── api/
│   │   ├── router.py        # junta los routers de los módulos bajo /api/v1
│   │   └── deps.py          # sesión de BD, usuario actual, permisos
│   ├── core/                # configuración, base de datos, Clerk, errores
│   ├── modules/
│   │   ├── auditoria/  identidad/  estructura_academica/  planes_estudio/  programacion/
│   │   ├── matricula/  evaluacion/  asistencia/  tramites/  constancias/  reportes/
│   └── seed/                # datos ficticios y usuarios de demostración en Clerk
└── tests/                   # replica la estructura de modules/
```

Cada módulo tiene la misma forma:

| Archivo | Responsabilidad |
|---|---|
| `router.py` | endpoints: valida entrada, llama al servicio, devuelve el schema. **Sin reglas de negocio.** |
| `service.py` | reglas de negocio (cupos, prerrequisitos, cruces) |
| `models.py` | tablas de SQLAlchemy |
| `schemas.py` | modelos de Pydantic de la API (separados de las tablas) |
| `exceptions.py` | errores propios del módulo |

**Reglas de dependencia**

- Capas: `main` y `seed` → `api` → `modules` → `core`. Una capa solo importa de las de abajo.
- Entre módulos (de arriba hacia abajo; los de una misma fila no se importan entre sí):
  `reportes` · `constancias | tramites` · `evaluacion | asistencia` · `matricula` · `programacion` ·
  `planes_estudio` · `estructura_academica` · `identidad` · `auditoria`.
- Entre módulos se llaman servicios, no se consultan tablas ajenas (excepción: `reportes`, que solo lee).
- Nombres en español y `snake_case`.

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

[tool.importlinter]
root_package = "app"

[[tool.importlinter.contracts]]
name = "Capas de la aplicación"
type = "layers"
layers = ["app.main | app.seed", "app.api", "app.modules", "app.core"]

[[tool.importlinter.contracts]]
name = "Dependencias entre módulos"
type = "layers"
containers = ["app.modules"]
layers = [
  "reportes", "constancias | tramites", "evaluacion | asistencia", "matricula",
  "programacion", "planes_estudio", "estructura_academica", "identidad", "auditoria",
]
```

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
```

**Clerk**: `authenticate_request_async` con `jwt_key` (verifica sin red) y `authorized_parties`. El claim
`external_id` del token identifica a la persona en nuestra BD; si falta, `403`. Detalle en DECISIONES_BACKEND (Drive).

**CORS**: `CORSMiddleware` con los orígenes de `CORS_ORIGINS` (el servidor de Vite en desarrollo).

## 7. Comandos

| Comando | Qué hace |
|---|---|
| `docker compose up -d` | levanta PostgreSQL |
| `uv run fastapi dev` | API con recarga en http://localhost:8000 (docs en `/docs`) |
| `uv run alembic upgrade head` | aplica migraciones |
| `uv run pytest` | pruebas |
| `uv run ruff check . && uv run ruff format --check .` | lint y formato |
| `uv run pyright` | tipos |
| `uv run lint-imports` | verifica los límites entre capas y módulos |

## 8. Pruebas

- Un test mínimo por comportamiento nuevo: el más pequeño que falla si la lógica se rompe.
- `httpx.AsyncClient` con `ASGITransport(app=app)` y `@pytest.mark.anyio`, contra PostgreSQL real.
- La autenticación se reemplaza en pruebas con `app.dependency_overrides`.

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
- CI (GitHub Actions, se crea con el esqueleto): en cada PR corre ruff, pyright, lint-imports y pytest con un PostgreSQL de servicio.
- El flujo de trabajo con agentes (spec → developer → reviewer) está en `CLAUDE.md` de la carpeta `Proyecto-SGA`.
