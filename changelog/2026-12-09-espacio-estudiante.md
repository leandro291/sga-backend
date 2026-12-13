# feat: espacio de trabajo del estudiante (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/22
- **Spec:** 2026-12-09-espacio-estudiante-back.md

## Qué cambió
- `GET /api/v1/estudiante/inicio` (solo estudiante): `fecha`, `hora`, `periodo` en curso, `clases` de hoy con su `estado`
  (`terminada`, `ahora` o `pendiente`, calculado con `ahora()`), `matricula` del periodo en curso, `deuda_pendiente` y
  `siguiente` (periodo de matrícula con su plazo y el estado de la matrícula del estudiante). Las clases salen solo
  de una matrícula `completado`. Sin periodo en curso: `200` con `periodo`, `matricula` y `clases` vacíos.
- `programacion` suma `periodo_actual` y `clases_del_dia`; `estructura_academica` y `planes_estudio` suman
  `nombres_de_aulas` y `nombres_de_cursos`; `matricula` suma `inicio_estudiante` y sus schemas.
- Pruebas: clases del jueves a las 11:20, matrícula y siguiente, domingo, sin periodo en curso, borrador sin horario,
  límites de `_estado_clase` y permisos.
- `SYSTEM-DESIGN.md` §7, `ARCHITECTURE.md` §9 y `CLAUDE.md`.

## Por qué
Tarjeta 2.1 (RF-12, RF-20, RF-43, RF-45): la portada del estudiante muestra sus clases de hoy y su matrícula con datos
reales, en una sola llamada. Los anuncios, accesos y el último trámite son texto fijo del front.

## Riesgo
Sin migraciones ni cambios en `/yo`. «Ahora» usa el reloj real con la fecha de `FECHA_DEMO`: visto de noche, todas
las clases del jueves salen `terminada`. Alejandra tiene deuda en el seed, así que la portada la muestra pendiente
hasta la 3.5.
