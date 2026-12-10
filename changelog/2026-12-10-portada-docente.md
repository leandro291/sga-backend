# feat: portada del docente (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/28
- **Spec:** 2026-12-10-portada-docente-back.md

## Qué cambió
- `GET /api/v1/docente/inicio` (solo docente): `fecha`, `hora`, `periodo` en curso, `secciones` (código y nombre del curso, sección y `bloques` de horario con aula),
  `clases` de hoy con su `estado` y `calendario` del periodo con su `estado`. Sin periodo en curso, `200` con listas vacías.
- `programacion` suma `inicio_docente`, `secciones_del_docente`, `grupos_de_secciones` y `calendario_del_periodo`.
- `ClaseDeHoy`, `EstadoClase` y `estado_clase` pasan de `matricula` a `programacion` (`matricula` los importa): el OpenAPI de
  `/estudiante/inicio` no cambia.
- `SeccionDelDocente` pierde `dias` y gana `curso_codigo` y `bloques` (`BloqueDelDocente`: tipo, día, inicio, fin y aula, de los
  horarios de la sección y de sus grupos); `planes_estudio` suma `codigos_de_cursos`.
- `calendario_del_periodo` lee `hoy()` una vez; `estado_clase` lleva docstring.
- Pruebas: secciones y bloques con aula, persona sin secciones, clases del jueves y del viernes (grupos), domingo, calendario, vacaciones y permisos (el 401 con su mensaje).
- `SYSTEM-DESIGN.md` §7, `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 5.1 (RF-10, RF-37, RF-43): el docente ve sus secciones, sus clases de hoy y el calendario.

## Riesgo
Sin migraciones, cambios de seed ni dependencias. Puede dar conflictos con las ramas de la 5.2 y la 7.2
(`app/api/router.py`, `programacion/service.py`, `schemas.py`, `ARCHITECTURE.md`); `secciones_del_docente` tiene la
misma firma y el mismo cuerpo que en `feature/material-clase`.
El contrato cambia aquí mismo (`dias` desaparece, `bloques` y `curso_codigo` aparecen); solo lo lee el front de la 5.1, que
se ajusta en su PR. `secciones_del_docente` sigue idéntica a la de `feature/material-clase` y `feature/secciones-alumnos`
(sin diferencia); esas ramas no tienen `SeccionDelDocente`, `BloqueDelDocente` ni `inicio_docente`, así que el choque posible
es solo textual (final de `schemas.py` y `service.py`).
