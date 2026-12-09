# feat: Mis Cursos del estudiante (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/26
- **Spec:** 2026-12-09-mis-cursos.md

## Qué cambió
- `GET /api/v1/estudiante/cursos` (solo estudiante): el periodo actual y los pasados con matrícula `completado`, del
  más nuevo al más viejo, con su `estado` (`en_curso` o `finalizado`, calculado con `hoy()`) y sus cursos: sección,
  docente, `enlace_clase` y horario semanal con aula y grupo. Un periodo que aún no empieza no sale, aunque su
  matrícula esté completada (pedido del director tras probar).
- `programacion` suma `periodos_por_id` y `secciones_por_id`; `clases_del_dia` pasa a `clases_programadas`, con `dia`
  opcional, y `ClaseProgramada` suma `dia`. `identidad` suma `nombres_de_docentes`; `matricula`,
  `cursos_del_estudiante` y sus schemas.
- Pruebas: periodos del seed sin el borrador, curso con docente, horario y enlace, límites del `estado`, 2027A
  completada que no sale, permisos y las consultas nuevas.
- `SYSTEM-DESIGN.md` §7 y `ARCHITECTURE.md`.

## Por qué
Tarjeta 4.1 (RF-12, RF-38): el alumno ve los cursos del periodo actual y de los que ya llevó, y entra a su aula virtual.

## Riesgo
Sin migraciones, cambios de seed ni dependencias. La portada usa `clases_programadas` con el día de hoy y responde
igual. Puede dar conflictos al mergear `feature/deudas-pagos` (`app/api/router.py`, `matricula/{service,schemas}.py` y
documentos).
