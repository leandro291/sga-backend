# feat: ver los cursos de cada plan de estudios (backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/44
- **Spec:** 2026-12-13-ver-cursos-por-plan.md

## Qué cambió
- `GET /api/v1/estudiante/planes/{plan_id}` (solo estudiante): `ciclos` y `cursos` de un plan de la carrera del alumno, sin
  estados, notas ni periodos. Un plan de otra carrera o inexistente da `404`. Solo lee.
- `GET /api/v1/estudiante/plan-academico`: cada elemento de `planes[]` gana `id`.
- Documentos: `SYSTEM-DESIGN.md` (flujo «Plan académico») y `ARCHITECTURE.md` (rutas).

## Por qué
El estudiante elige un plan en «Plan Académico» y ve sus cursos (RF-06 a RF-08).

## Riesgo
Bajo: endpoint nuevo de solo lectura y un campo agregado. Sin migraciones, seed ni dependencias.
