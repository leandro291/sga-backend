# feat: registro de asistencia del docente (7.1, back)

- **Fecha:** 2026-12-12
- **PR:** https://github.com/leandro291/sga-backend/pull/40
- **Spec:** 2026-12-12-asistencia-docente-back.md

## Qué cambió
- `GET /api/v1/secciones/{seccion_id}/sesiones` (solo docente, sección suya): las 16 semanas de cada bloque de la sección y de
  sus grupos, por semana, día y hora de inicio, con fecha, aula, grupo, `estado` (`programada`, `pendiente` o `registrada`) y
  `ahora` (en curso).
- `GET` y `PUT /api/v1/secciones/{seccion_id}/sesiones/{horario_id}/{semana}`: los alumnos de la sesión con su marca (A, T, F
  o J), sus faltas, programadas e `inhabilitado`, y el guardado de las marcas. En teoría toda la sección; en práctica o
  laboratorio, solo el grupo del bloque. El `PUT` trae una marca por alumno, es todo o nada y usa un upsert que solo cambia
  `registrada_en` en las marcas nuevas o corregidas. `409` si la sesión no empezó o el periodo no es el actual; `422` si las
  marcas no cuadran con los alumnos.
- `AsistenciaAlumno.inhabilitado` (`asistencia.service.esta_inhabilitado`): `faltas × 10 ≥ programadas × 3`, en enteros y
  sin usar el `porcentaje` redondeado. Solo informa; `J` y `T` no suman.
- `programacion.horarios_de_seccion`: periodo y bloques de una sección suya con aula y código de grupo.
- Seed: en las 3 secciones del docente de la demo la última sesión ya empezada (3 dic, 9:40) queda sin marcas, para que haya
  una `pendiente`. Cambian las «clases registradas» de ISEE504 01S (27 de 32) y ISEE302 03S (25 de 32); la 02S sigue en 27 y
  Alejandra, con 2 faltas de 32.
- Documentos: `SYSTEM-DESIGN.md` (regla 8 y flujo «Registro de asistencia»), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 7.1 (RF-26 y RF-27): el docente toma y corrige la asistencia de cada sesión y se entera de quién llegó al 30 % de
faltas. El front genera sus tipos con este contrato.

## Riesgo
Sin migraciones, tablas ni dependencias. El seed cambia: hay que volver a correr `python -m app.seed` y, después,
`python -m app.seed.clerk` y `python -m app.seed.cloudinary`. `ahora()` mezcla la
fecha de la demo con la hora real, así que fuera de las 9:40 las sesiones de «hoy» cambian de estado (las pruebas la fijan).
`app/api/docente.py` crece (unas 370 líneas); si molesta, partirlo en otra tarjeta.
