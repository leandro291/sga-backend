# CLAUDE.md

API del SGA (intranet académica) en Python 3.13 + FastAPI + SQLAlchemy async + PostgreSQL. Guía de instalación: `docs/SETUP.md`.

## Comandos

```bash
docker compose up -d                                  # PostgreSQL 18 (publica el 5432)
uv run fastapi dev                                    # API en http://localhost:8000 (docs en /docs)
uv run alembic upgrade head                           # migraciones
uv run pytest                                         # pruebas (necesitan PostgreSQL)
uv run pytest tests/api/test_salud.py::test_salud_con_bd_caida_responde_503   # una sola prueba
uv run ruff check . && uv run ruff format --check .   # lint y formato (sin --check formatea)
uv run pyright                                        # tipos
uv run lint-imports                                   # límites entre capas
```

CI (`.github/workflows/ci.yml`) corre estos mismos pasos en cada PR con un PostgreSQL de servicio, hace antes `uv sync --locked` y define su propia `DATABASE_URL`.

## Documentos

Lee solo el que necesites; no se importan solos.

- `docs/SETUP.md`: para instalar, correr los comandos de calidad y ver la configuración inicial.
- `docs/ARCHITECTURE.md`: para crear o tocar módulos, capas, import-linter, Clerk, PDF y QR, y saber por qué se eligió cada herramienta.
- `docs/SYSTEM-DESIGN.md`: para requisitos (RF-xx), reglas de negocio, entidades y flujos (matrícula, constancias).
- `changelog/`: una entrada por PR, con la plantilla de `../docs/PLANTILLA-CHANGELOG.md`.
- Mapa de documentos comunes a ambos repos: `../CLAUDE.md` (ya se carga solo).

## Arquitectura

- Capas con dependencias solo hacia abajo: `app.main` → `app.api` → `app.core`.
  - `main.py`: crea la app (lifespan que cierra el engine, CORS, router).
  - `api/`: `router.py` (prefijo `/api/v1`) y `deps.py` (alias `SesionBD`).
  - `core/`: `config.py` (`Settings`) y `db.py` (engine y `session_factory` async).
- Más adelante se suman `app/modules/` y `app/seed/` (árbol y orden de módulos en `docs/ARCHITECTURE.md`). Cada módulo de dominio tiene `router.py`, `service.py`, `models.py`, `schemas.py` y `exceptions.py`; el router no lleva reglas de negocio (van en el servicio).
- El contrato de import-linter (`pyproject.toml`) está REDUCIDO a `main → api → core`. Al crear el primer módulo hay que ampliarlo a los dos contratos de `docs/ARCHITECTURE.md` §4 (hay un comentario `ponytail:` que lo recuerda).
- Pruebas en `tests/`, con `httpx.AsyncClient` + `ASGITransport` y `@pytest.mark.anyio` (el fixture `anyio_backend` fija `asyncio`).

## Cosas no obvias

- `GET /api/v1/salud` responde 200 o 503 con el mismo cuerpo `Salud` (`api`, `base_datos`); 503 cuando la BD no contesta.
- `uv run pytest` necesita PostgreSQL real y `DATABASE_URL` (del entorno o de `.env`). La app lo exige al importar `app.core.config`.
- El Compose publica el puerto 5432: si otro PostgreSQL local ya lo usa, el contenedor no levanta; ajusta el puerto publicado y `DATABASE_URL` en tu `.env`.
- `settings = Settings()` lleva un `# pyright: ignore[reportCallIssue]` a propósito: `database_url` llega del entorno, no como argumento.
- Alembic es async (plantilla `-t async`) y toma la URL de `settings`, no de `alembic.ini`. `target_metadata = None` en `migrations/env.py` hasta que existan modelos; al crear el primero, registrar ahí su `Base.metadata`.
- CORS: solo los orígenes de `CORS_ORIGINS` (separados por coma; por defecto `http://localhost:5173`).
- Ruff excluye los `*.md` (`extend-exclude`), porque la documentación lleva ejemplos de código sin formatear.
- `.env` está ignorado por git; solo se versiona `.env.example`.
