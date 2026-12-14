# fix: el promedio final divide entre el peso total del curso (backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/57
- **Spec:** build normal

## Qué cambió
- El promedio final es `Σ(peso·nota)` entre el peso de **todas** las evaluaciones del curso: lo que falta cuenta 0 (un 15 en
  una evaluación de 20 % da 3; dos, 6). Antes dividía solo entre los pesos de las que ya contaban.
- Cada nota registrada cuenta, aunque su unidad esté incompleta. Las notas por unidad y el redondeo no cambian.
- Documentos: `SYSTEM-DESIGN.md` (regla 10 y «Secciones y alumnos»).

## Por qué
Un solo examen de 20 % daba como promedio su propia nota.

## Riesgo
Medio: en el periodo en curso bajan `promedio`, `prom_final`, `promedio_parcial` y el `PROM FINAL` del Excel. Los periodos
cerrados dan lo mismo. Sin cambios de API, migraciones, seed ni dependencias.
