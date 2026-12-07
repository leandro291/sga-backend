# docs: fija los valores del reglamento y el volumen del seed

- **Fecha:** 2026-12-06
- **PR:** https://github.com/leandro291/sga-backend/pull/7
- **Spec:** build normal (tarjeta 0.3)

## Qué cambió
- `SYSTEM-DESIGN.md` §4: valores decididos por el director, con la UNAC como referencia: 22 créditos; notas de 0 a 20,
  aprobatoria 11, promedio entero con redondeo «mitad hacia arriba»; periodo de 16 semanas y 4 unidades de 4.
- Regla 8: el 30 % de inasistencia se calcula sobre todas las sesiones programadas del alumno (teoría y su
  práctica o laboratorio), no solo las dictadas; las J no cuentan y las T no son faltas.
- Regla 11 y RF-23: unidad vigente por calendario; la fecha límite de cada unidad es el fin de sus semanas (U4 = 18 de
  dic), así siempre hay una sola unidad editable. El seed la carga en `evento_calendario`; a futuro la pone la
  administración. Al vencer se bloquea y publica sola si no se publicó. El acta se cierra al vencer el plazo de la
  Unidad 4, no al publicar.
- Toda evaluación pertenece a una unidad: EP a la U2 y EF a la U4 (regla 11). RF-22 añade la publicación automática.
- Número de matrículas por curso: fuera del MVP (futuro), en §1 y §8; §9 conserva «prerrequisitos, cruces y cupo de
  los grupos».
- §9: bullet «Pendiente de modelo (tarjeta 0.4)» con lo que el modelo no soporta aún.
- §8: fase 0 marca «valores del reglamento» como hechos; fase 6 incluye bloqueo y cierre por fecha. §9: volumen del
  seed decidido (cupo de 22 por sección).

## Por qué
El seed y los servicios necesitan valores concretos y un volumen acordado antes de modelar.

## Riesgo
Solo documentación. `MODELO-DATOS.md` no cambia, así que la regla 11 queda por delante del modelo hasta la tarjeta
0.4: `evento_calendario.tipo` sin fecha límite por unidad, `acta.cerrada_por` obligatoria sin usuario en el cierre
automático, `evaluacion.publicada_en` sin valor en la publicación automática, `unidad.numero` sin CHECK 1–4 y
`evaluacion.unidad_numero` opcional.
