# feat: inicio de sesión con Google o código y contraseña (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/33
- **Spec:** 2026-12-10-inicio-sesion.md

## Qué cambió
- `app.seed.clerk` pone a las dos cuentas de demo su código como username (la alumna, `2415210318`; el docente,
  `100001`, que solo vive en Clerk) y la contraseña de `DEMO_PASSWORD`. Las que ya existen se actualizan, sin borrarlas.
- Variable nueva `DEMO_PASSWORD`: sin ella el comando se detiene sin tocar nada.
- La API no cambia: sigue identificando a la persona por `external_id`.
- Documentos: `SETUP.md` (variables y pasos de Clerk), `ARCHITECTURE.md` §6 y `SYSTEM-DESIGN.md` §7.

## Por qué
Tarjeta 1.1 (RF-01 y RF-02): estudiante y docente entran con Google o con su código y contraseña.

## Riesgo
Antes de correr el comando hay que cambiar la instancia de Clerk, que es compartida (`SETUP.md` §7: Invite-only y
username opcional y numérico). Un `.env` con `DEMO_PASSWORD` impide arrancar el backend en una rama sin este cambio.
