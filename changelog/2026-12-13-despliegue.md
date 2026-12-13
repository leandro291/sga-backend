# chore: prepara la API para publicarla en Render

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/51
- **Spec:** 2026-12-13-despliegue.md

## Qué cambió
- `Dockerfile`: al arrancar aplica las migraciones (`alembic upgrade head`) y luego sirve; `fastapi run` lee `PORT`.
- `.dockerignore`: ningún `*.csv` entra en la imagen.
- `render.yaml`: Blueprint del servicio `sga-api` (Docker, gratuito, Virginia, rama `main`), sin secretos.
- Documentos: `SETUP.md` (§10 «Despliegue», con el borrado de un invitado), `ARCHITECTURE.md` y `SYSTEM-DESIGN.md`
  (regla de datos: los estudiantes invitados son reales y se borran en Neon, Clerk y Stripe). El orden B (Render) → C
  (Vercel) usa la URL prevista del front `https://sga-intranet.vercel.app`, que se confirma en C.
  `main` queda como rama por defecto; `develop`, de integración.

## Por qué
El SGA se publica como demo en línea (Vercel, Render y Neon).

## Riesgo
Cada arranque del contenedor migra la base de `DATABASE_URL`, también con `docker run` en local. Sin probar en Render ni
contra Neon.
