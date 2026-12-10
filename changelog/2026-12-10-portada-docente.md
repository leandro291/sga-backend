# feat: portada del docente (backend)

- **Fecha:** 2026-12-10
- **PR:** pendiente
- **Spec:** 2026-12-10-portada-docente-back.md

## Qué cambió
- `GET /api/v1/docente/inicio` (solo docente): `fecha`, `hora`, `periodo` en curso, `secciones` (curso, sección y días),
  `clases` de hoy con su `estado` y `calendario` del periodo con su `estado`. Sin periodo en curso, `200` con listas vacías.
- `programacion` suma `inicio_docente`, `secciones_del_docente`, `grupos_de_secciones` y `calendario_del_periodo`.
- `ClaseDeHoy`, `EstadoClase` y `estado_clase` pasan de `matricula` a `programacion` (`matricula` los importa): el OpenAPI de
  `/estudiante/inicio` no cambia.
- Pruebas: secciones y días, clases del jueves y del viernes (grupos), domingo, calendario, vacaciones y permisos.
- `SYSTEM-DESIGN.md` §7, `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 5.1 (RF-10, RF-37, RF-43): el docente ve sus secciones, sus clases de hoy y el calendario.

## Riesgo
Sin migraciones, cambios de seed ni dependencias. Puede dar conflictos con las ramas de la 5.2 y la 7.2
(`app/api/router.py`, `programacion/service.py`, `schemas.py`, `ARCHITECTURE.md`); `secciones_del_docente` tiene la
misma firma y el mismo cuerpo que en `feature/material-clase`.
