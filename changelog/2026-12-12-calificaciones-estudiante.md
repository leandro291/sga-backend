# feat: calificaciones del estudiante (8.1, back)

- **Fecha:** 2026-12-12
- **PR:** https://github.com/leandro291/sga-backend/pull/42
- **Spec:** 2026-12-12-calificaciones-estudiante-back.md

## Qué cambió
- `GET /api/v1/estudiante/calificaciones` (solo estudiante): por periodo ya empezado de su matrícula `completado` (más nuevo
  primero) y por curso, la nota de U1 a U4 con su `estado` (`publicada`, `sin_publicar` o `pendiente`), `limite`,
  `publicada_el` (fecha de Lima), la fórmula (pesos) y el `promedio` final.
- Solo se ve lo publicado: la nota que el docente escribió en una unidad sin publicar sale `null`, y el `promedio` solo sale
  cuando ninguna unidad con evaluaciones está `pendiente`. Solo lee: no escribe ni crea actas (se derivan del calendario).
- `evaluacion/calificaciones.py` (nuevo) reutiliza `service.notas_de_detalles` (antes privada, solo renombrada) para que el
  promedio sea el mismo que ve el docente.
- `matricula.service.detalles_del_estudiante`: sección → `detalle_id` de su matrícula `completado` de un periodo.
- Documentos: `SYSTEM-DESIGN.md` (flujo «Calificaciones del estudiante»), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 8.1 (RF-24): el alumno ve U1 a U4 y su promedio, solo con notas publicadas. El front genera sus tipos con este contrato.

## Riesgo
Sin migraciones, tablas ni dependencias; el seed no cambia. Una nota no publicada nunca debe llegar al alumno: lo cubre
`test_unidad_sin_publicar_no_muestra_la_nota`. Varias consultas por periodo (unos 5 periodos): se deja un comentario `ponytail:`.
