# feat: plan académico del estudiante (9.1, backend)

- **Fecha:** 2026-12-12
- **PR:** https://github.com/leandro291/sga-backend/pull/43
- **Spec:** 2026-12-12-plan-academico-back.md

## Qué cambió
- `GET /api/v1/estudiante/plan-academico` (solo estudiante): el plan del alumno ciclo por ciclo con el estado de cada curso
  (aprobado con nota y periodo, cursando, habilitado, pendiente), resumen de cursos y créditos (electivos aparte), promedio
  ponderado, los planes de su carrera y las equivalencias con el plan 2026 (`null` si el plan no tiene). Solo lee.
- Código nuevo en `evaluacion/avance.py` y sus schemas. Aprobado = nota final ≥ 11 en un periodo con la U4 vencida (regla 11);
  una nota sin publicar nunca aprueba. `merito._publicado` y `merito._ponderado` pasan a ser públicos (`publicado`, `ponderado`)
  sin cambiar su lógica.
- `planes_estudio.service`: `planes_de_la_carrera` y `equivalencias_de`; `CursoDelPlan` suma las horas de teoría, práctica y
  laboratorio. `matricula.service`: `ficha_del_estudiante` y `detalles_matriculados` (el mismo helper de #41, con el mismo texto).
- Documentos: `SYSTEM-DESIGN.md` (flujo «Plan académico»), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 9.1 (RF-06 a RF-09, RF-28, RF-29): el estudiante ve qué aprobó, qué cursa, qué puede llevar y qué le falta. El front solo
muestra lo que manda el servidor.

## Riesgo
Sin migraciones, seed ni dependencias nuevas. `detalles_matriculados` coincide con el de #41 (8.2) y choca con
`detalles_del_estudiante` de #42 (8.1): se resuelve al rebasar. Unas 5 consultas por periodo y hasta 6 periodos por petición.
