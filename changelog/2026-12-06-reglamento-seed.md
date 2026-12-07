# docs: fija los valores del reglamento y el volumen del seed

- **Fecha:** 2026-12-06
- **PR:** pendiente
- **Spec:** build normal (tarjeta 0.3)

## Qué cambió
- `SYSTEM-DESIGN.md` §4: valores decididos por el director, con la UNAC como referencia: 22 créditos; notas de 0 a 20,
  aprobatoria 11, promedio entero con redondeo «mitad hacia arriba»; periodo de 16 semanas y 4 unidades de 4.
- Regla 8: el 30 % de inasistencia se calcula sobre todas las sesiones programadas del alumno (teoría y su
  práctica o laboratorio), no solo las dictadas; las J no cuentan y las T no son faltas.
- Regla 11 y RF-23: unidad vigente por calendario, con fecha límite en `evento_calendario`; al vencer se bloquea y
  publica sola si no se publicó. El acta se cierra al vencer el plazo de la Unidad 4, no al publicar.
- Número de matrículas por curso: fuera del MVP (futuro), en §1 y §8; §9 conserva «prerrequisitos, cruces y cupos».
- §8: fase 0 marca «valores del reglamento» como hechos; fase 6 incluye bloqueo y cierre por fecha. §9: volumen del
  seed decidido (cupo de 22 por sección).

## Por qué
El seed y los servicios necesitan valores concretos y un volumen acordado antes de modelar.

## Riesgo
Ninguno: solo documentación.
