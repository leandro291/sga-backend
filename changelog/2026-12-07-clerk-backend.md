# feat: verifica la sesión de Clerk y exige rol en el backend

- **Fecha:** 2026-12-07
- **PR:** https://github.com/leandro291/sga-backend/pull/10
- **Spec:** 2026-12-07-clerk-backend.md (tarjeta 0.6)

## Qué cambió
- `clerk-backend-api` 7.2.0. `app/core/clerk.py` verifica el token de sesión en local (`verify_token_async` con la PEM
  de `CLERK_JWT_KEY` y `CLERK_AUTHORIZED_PARTIES` contra `azp`); sin la clave, `500`.
- `app/api/deps.py`: `claims_del_token` (`HTTPBearer`; `401` con `WWW-Authenticate: Bearer`), `usuario_actual` (busca
  `usuario` por el claim `external_id`, exige que `clerk_user_id` sea el `sub` y deja solo los roles con su fila de
  subtipo, regla 9), `UsuarioActual` y `requiere_rol(*roles)` (`403`). El permiso es el propio rol.
- `GET /api/v1/yo`: la persona y sus roles válidos; exige `estudiante` o `docente`.
- Servicios: `identidad` (`buscar_usuario`, `es_docente`, `enlazar_usuario` y el schema `Yo`) y `matricula`
  (`es_estudiante`).
- `uv run python -m app.seed.clerk`: crea en Clerk (si faltan, buscándolas por `external_id`) las cuentas de Alejandra
  Quispe y del Dr. Villanueva, sin contraseña ni invitación, y las enlaza con `usuario` y `usuario_rol` (organización
  raíz). Exige `CLERK_SECRET_KEY` y correos `@unac.edu.pe` en `DEMO_CORREO_ESTUDIANTE` y `DEMO_CORREO_DOCENTE`.
- `Settings` y `.env.example`: `CLERK_SECRET_KEY`, `CLERK_JWT_KEY`, `CLERK_AUTHORIZED_PARTIES`,
  `DEMO_CORREO_ESTUDIANTE` y `DEMO_CORREO_DOCENTE`, todas opcionales.
- Pruebas sin red: `401` y `403` de `/yo`, `200` por rol, regla 9, `requiere_rol` y `enlazar_usuario` idempotente
  (fixture `sesion_demo` en `tests/conftest.py`).
- Documentos: `SETUP.md` (§3, §6, §7 con los pasos manuales en Clerk), `ARCHITECTURE.md` (§1, §6, §8, §9),
  `SYSTEM-DESIGN.md` (§7 y §9) y `CLAUDE.md`.

## Por qué
El backend no sabía quién lo llamaba. Cubre RF-01 (parte del backend), RF-02 por rol y la regla 9; la 0.7 (front)
usará `/yo`.

## Riesgo
Verificación local: una sesión cerrada en Clerk vale hasta que su token vence, y si Clerk rota la clave todo responde
`401` hasta copiar la PEM nueva. Recargar el seed borra `usuario` y `usuario_rol`: `/yo` responde `403` hasta volver a
correr `app.seed.clerk`. Una variable del `.env` que `Settings` no declara impide arrancar. El comando no se probó
contra Clerk: lo corre el director tras los pasos manuales.
