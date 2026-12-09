# feat: matrícula con validaciones y «Matricular»

- **Fecha:** 2026-12-09
- **PR:** [#21](https://github.com/leandro291/sga-backend/pull/21)
- **Spec:** 2026-12-08-matricula-completar-back.md

## Qué cambió
- `GET` y `PUT /api/v1/matricula` suman `max_creditos` y `validacion`: `creditos` de los cursos elegidos, `cruces`
  (`cursos`, `dia` de 1 a 7 e `inicio` del cruce; cuentan los bloques de la sección y solo los del grupo elegido),
  `sin_cupo` (cursos cuya sección o grupo tiene más ocupados que cupo) y `correquisitos` (`curso`, `requiere`). Lista
  vacía = la regla se cumple.
- `POST /api/v1/matricula/completar` (solo estudiante): bloquea la matrícula, revisa la forma, la validación, los
  créditos (al menos un curso y el máximo del periodo) y la deuda, y la pasa a `completado` con `completada_en` y una
  fila de auditoría (`actualizar`, `estado`). `422` «No puedes matricularte: …» con todos los motivos, o los de forma
  del `PUT`; `409` si ya estaba completada. Ya matriculado, la matrícula queda bloqueada: el `PUT` y otro `POST`
  responden `409`.
- El `PUT` reserva cupo: bloquea la matrícula y las secciones que entran (`FOR UPDATE`), cuenta y responde `409`
  «Esa sección ya no tiene cupo.» o «Ese grupo ya no tiene cupo.». Un choque de `UNIQUE` al crear responde `409`
  «Otra matrícula se guardó a la vez; inténtalo de nuevo.» (antes `500`).
- `periodo_de_matricula` elige primero el periodo (el siguiente a hoy) y luego su evento `matricula`; sin evento no hay
  periodo. `PeriodoMatricula` suma `max_creditos`. `cursos_del_plan` suma `correquisitos`. `programacion` suma
  `bloquear_secciones`.
- Pruebas: validación de Alejandra, cruces de teoría y del grupo elegido, una por regla del `POST`, bloqueo,
  cupo al guardar, dos `PUT` a la vez, número repetido y permisos; la fixture `escena` restaura deuda, máximo de
  créditos, cupos, fechas y correquisitos.
- Corrección de la revisión: el `PUT` solo revisa el cupo de la sección en las altas nuevas; quien cambia de grupo dentro de
  una sección llena (con él dentro) ya no recibe `409`, y solo se revisa el cupo del grupo nuevo. `completar` lanza un error
  explícito en vez de un `assert`.
- `SYSTEM-DESIGN.md` §7 aclara que el `PUT` bloquea también las secciones que cambian de grupo y que el cupo de sección
  solo se cuenta en las que entran.
- `SYSTEM-DESIGN.md` §7 (validación en la respuesta, cupo reservado, «Matricular» y la regla de bloqueo),
  `ARCHITECTURE.md` §9 y `CLAUDE.md`.
- Pendientes anotados en `SYSTEM-DESIGN.md` §9: desbloquear una matrícula completada, la deuda de Alejandra en el seed y el tope de créditos del `PUT`.

## Por qué
Segunda mitad de RF-16 y RF-20, más RF-35 (tarjeta 3.2): el estudiante ve si su borrador cumple las reglas y se
matricula; el cupo no se pasa aunque dos guarden a la vez.

## Riesgo
Sin migraciones. Una matrícula completada no se puede deshacer desde la app: para volver a probar hay que correr el
seed otra vez. Alejandra tiene deuda en el seed, así que su «Matricular» falla hasta la 3.5. Un borrador abandonado
ocupa cupo hasta que exista cierre de plazo. Los `PUT` a una misma sección se hacen en fila.
