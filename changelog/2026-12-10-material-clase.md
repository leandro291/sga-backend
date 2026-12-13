# feat: material de clase del docente (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/29
- **Spec:** 2026-12-10-material-clase-back.md

## Qué cambió
- `GET /api/v1/docente/material` (solo docente): sus secciones del periodo en curso con sílabo, 4 unidades, 16 semanas
  (tema y material) y `semana_actual`. Sin periodo en curso, `200` con `periodo: null`.
- `POST /api/v1/secciones/{id}/material/enlaces` (JSON): enlace o grabación de una semana, sin archivo. La dirección
  de más de 2048 caracteres responde el mismo `422` «Escribe una dirección que empiece con https://» (el regex es
  cuadrático; el largo se mide antes de correrlo).
- `POST /api/v1/secciones/{id}/material` con sílabo: **reemplaza** al anterior (misma fila, auditoría `actualizar`) y
  borra su archivo de Cloudinary; ya no responde `409` «La sección ya tiene sílabo.» (cambia el contrato de la 0.13).
- `PATCH /api/v1/material/{id}` (solo el título) y `DELETE /api/v1/material/{id}`; el sílabo no se renombra ni se quita
  (`422`).
- `uv run python -m app.seed.cloudinary`: sílabo de demo (PDF ficticio) de las tres secciones del lienzo; se puede repetir.
- `evaluacion/service.py` nace como ensamblador de la lectura; `programacion` suma las consultas y `planes_estudio`,
  `codigos_de_cursos`.
- Pruebas por endpoint y del comando de demo; fixtures comunes (`falso`, `escena`). Documentos: `ARCHITECTURE.md` §8 y §9,
  `SYSTEM-DESIGN.md` §7, `SETUP.md` y `CLAUDE.md`.

## Por qué
Tarjeta 7.2 (RF-37 sílabos y RF-38 materiales): el docente ve y administra el material de sus secciones.

## Riesgo
Sin migraciones ni dependencias. Cambia el contrato del sílabo (nada del front lo usa aún). Reemplazar o quitar deja un
archivo huérfano en Cloudinary si su borrado falla (solo log). Conflictos probables con `worktrees/secciones-alumnos-*`:
`app/api/router.py`, `programacion/service.py` y `evaluacion/service.py`. Sin probar contra Cloudinary real: `overwrite` y
`destroy` de un `raw` autenticado quedan por confirmar.
