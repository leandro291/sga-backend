# feat: fórmula de calificación (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/32
- **Spec:** 2026-12-10-formula-calificacion.md

## Qué cambió
- `GET /api/v1/secciones/{seccion_id}/formula` (solo docente, sección suya): evaluaciones con peso, unidad, si son
  obligatorias y si están bloqueadas, más las que se pueden agregar.
- `PUT` en la misma ruta: reemplaza la fórmula con la lista completa `[{codigo, peso}]` del catálogo fijo (P1U1 a P1U4,
  EP, EF, IF y RS). `422` si no suma 100 o un peso o código no vale; `409` si toca una unidad vencida o publicada o
  quita una evaluación con notas. Una transacción con `FOR UPDATE` sobre las unidades y una entrada de auditoría.
- El promedio final de «Secciones y alumnos» pasa a ser ponderado: `Σ(peso·nota) / Σ(peso)` de las unidades que
  cuentan, en vez de la media simple de las unidades.
- Código nuevo en `evaluacion/formula.py`; endpoints en `app/api/docente.py`. Documentos: `ARCHITECTURE.md` y
  `SYSTEM-DESIGN.md` (regla 10 y §7).

## Por qué
Tarjeta 6.1 (RF-21): el docente edita los pesos del promedio final de sus secciones.

## Riesgo
Sin migraciones ni dependencias. Cambian los promedios de las secciones con pesos desiguales (EP y EF: 15/15/20/15/15/20);
las del Dr. Villanueva (4 × 25 %) quedan igual. En la demo solo la U4 está abierta (vence el 18 de diciembre); después,
todas las fórmulas de 2026B salen bloqueadas.
