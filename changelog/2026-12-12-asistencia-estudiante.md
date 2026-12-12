# feat: asistencia del estudiante (8.2, back)

- **Fecha:** 2026-12-12
- **PR:** https://github.com/leandro291/sga-backend/pull/41
- **Spec:** 2026-12-12-asistencia-estudiante-back.md

## Qué cambió
- `GET /api/v1/estudiante/asistencia` (solo estudiante; sin token `401`, otro rol `403`): para el periodo en curso, cada curso de
  su matrícula `completado`, por código de curso, con `programadas`, sus totales `A`, `T`, `F`, `J`, su `porcentaje`,
  `inhabilitado` y su marca en cada una de las 16 semanas de los bloques de su sección y de su grupo (no los de otros grupos).
  `marca` es `null` si la clase no tiene marca; `ahora` y `semana_actual` los calcula el back. Sin periodo en curso, `periodo`
  es `null`; sin matrícula completada (un borrador no cuenta), `secciones` va vacío; ambos con `200`.
- `asistencia/estudiante.py` (`asistencia_del_estudiante`) y sus esquemas. El % y la inhabilitación salen de
  `asistencia_de_seccion`: no se repite la regla 8.
- `matricula.detalles_matriculados` (sección → detalle y grupo, solo `completado`; `secciones_matriculadas` pasa a usarla) y
  `programacion.bloques_del_alumno`, que comparte con `horarios_de_seccion` la parte que arma aula y código de grupo.
- Documentos: `SYSTEM-DESIGN.md` (flujo «Registro de asistencia»), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 8.2 (RF-26 y RF-27): el alumno ve sus totales A/T/F/J y su % por sección. El front genera sus tipos con este contrato.

## Riesgo
Sin migraciones, tablas, dependencias ni cambios al seed. Solo lee: sin auditoría. `ahora()` mezcla la fecha de la demo con la
hora real, así que fuera de las 9:40 a 11:20 la clase «de ahora» cambia (las pruebas la fijan). El `GET` hace unas consultas
por sección (~5 cursos); si pesa, juntarlas. `_semana_actual` se repite aquí en 3 líneas (también existe en `evaluacion`).
