# CLAUDE.md

API del SGA (intranet académica): Python 3.13, FastAPI, SQLAlchemy async y PostgreSQL.

## Comandos

```bash
docker compose up -d && uv run alembic upgrade head   # PostgreSQL 18 y migraciones
uv run fastapi dev                                    # API en :8000 (docs en /docs)
uv run pytest tests/api/test_salud.py::test_salud_con_bd_caida_responde_503   # una sola prueba
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run lint-imports && uv run pytest
# el CI corre lo mismo, con `uv sync --locked` y su propia DATABASE_URL
```

## Arquitectura y no obvio
- Hoy `main` → `api` → `modules` → `core`; luego `seed/` (módulo = `router`, `service`, `models`, `schemas`, `exceptions`; hoy solo `models`): `docs/ARCHITECTURE.md`.
- import-linter: capas y módulos activos; `app.seed` entra en el contrato de capas con el seed (`docs/ARCHITECTURE.md` §4). Las FK en texto no las ve: van solo al mismo módulo o a uno de abajo.
- `GET /api/v1/salud` responde 200 o 503 con el mismo cuerpo.
- `pytest` necesita PostgreSQL vía `DATABASE_URL` y la BD migrada (`uv run alembic upgrade head`); si el 5432 está ocupado, cambia el puerto publicado y la URL en `.env`.
- Ruff excluye los `*.md`. `.env` está ignorado; solo se versiona `.env.example`.

## Documentos

- `docs/SETUP.md`: instalar y configurar por primera vez.
- `docs/ARCHITECTURE.md`: antes de crear o tocar módulos, capas, import-linter, Clerk, PDF y QR.
- `docs/SYSTEM-DESIGN.md`: requisitos (RF-xx), reglas de negocio, entidades y flujos.
- `changelog/`: una entrada por PR; copia el formato de las entradas existentes en `changelog/`.
- Reglas comunes de ambos repos: `CLAUDE.md` de la carpeta contenedora `Proyecto-SGA/` (solo local; Claude Code lo carga solo).
