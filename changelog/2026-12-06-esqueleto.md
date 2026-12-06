# feat: esqueleto del backend

- **Fecha:** 2026-12-06
- **PR:** https://github.com/leandro291/sga-backend/pull/2
- **Spec:** 2026-12-06-esqueleto-back.md

## Qué cambió
- Proyecto uv (Python 3.13) con Ruff, pyright, import-linter y pytest; PostgreSQL 18 en Docker Compose.
- App FastAPI con configuración (`pydantic-settings`), sesión async de SQLAlchemy y CORS por `CORS_ORIGINS`.
- `GET /api/v1/salud`: `200` si la base responde, `503` si falla, con el mismo cuerpo.
- Alembic con plantilla async (sin modelos aún) y pruebas del endpoint de salud.
- CI en cada PR: ruff, pyright, lint-imports y pytest con un PostgreSQL de servicio.
- Contrato de import-linter reducido a `app.main → app.api → app.core`.

## Por qué
El front necesita una API viva y las capas ya vigiladas.

## Riesgo
Ninguno: no hay datos ni modelos todavía.
