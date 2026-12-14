# fix: el alumno ve el promedio final aunque una unidad esté a medias (backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/65
- **Spec:** build normal

## Qué cambió
- `GET /api/v1/estudiante/calificaciones` devuelve `promedio` siempre que haya al menos una nota que cuente: las notas ya
  puestas sobre el peso de todo el curso (un 15 en una evaluación de 20 % da 3), igual que lo ve el docente. Antes salía
  `null` si alguna unidad con evaluaciones estaba incompleta y no vencida.
- `promedio` es `null` solo si ninguna evaluación cuenta. La `nota` de cada unidad no cambia: sigue `null` hasta tener todas
  sus evaluaciones.
- Documentos: `SYSTEM-DESIGN.md` (calificaciones del estudiante, punto 4). Corrige el spec `2026-12-13-notas-al-guardar.md` (D3).

## Por qué
El alumno no veía su `PROM FINAL` mientras una unidad estaba a medias, y lo acordado era contar las notas puestas.

## Riesgo
Bajo: en el periodo en curso, `promedio` deja de ser `null` en cursos con unidades a medias; el front debe mostrarlo. Sin
cambios de forma de la API, migraciones, seed ni dependencias.
