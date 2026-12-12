# feat: registro de notas del docente (6.2, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/34
- **Spec:** sin spec (corrección de hallazgos del reviewer; historial abajo)

## Qué cambió
- `GET /api/v1/secciones/{seccion_id}/notas` (solo docente, sección suya): evaluaciones de la fórmula con su peso y si son
  `editable` (solo las de la unidad vigente por calendario, regla 11, y mientras no esté publicada), estado de las 4 unidades (fecha límite, publicada, vencida), resumen de notas registradas y, por alumno, su
  nota en cada evaluación y su promedio final (el mismo cálculo de «Secciones y alumnos»).
- `PUT` en la misma ruta: guarda solo las celdas cambiadas, todo o nada. Nota de 0 a 20 con hasta 2 decimales; `null` borra
  la nota. `422` si la nota, la evaluación o el alumno no valen o una celda se repite; `409` si la celda no es de la unidad
  vigente o esa unidad está publicada. Una transacción con `FOR UPDATE` sobre las unidades y una sola entrada de auditoría por guardado,
  con las celdas antes y después; sin cambios reales no escribe ni audita.
- `GET /api/v1/secciones/{seccion_id}/notas/excel`: el `.xlsx` de la sección (`N.º`, `Código`, `Apellidos y nombres`, una
  columna por evaluación con su peso y `PROM FINAL`), con `generar_xlsx` de la 0.12. Nombre `Notas_{curso}_{sección}.xlsx`.
- Código nuevo en `evaluacion/notas.py`; rutas en `app/api/docente.py`. `formula._evaluaciones` y `_unidades_cerradas`
  pasan a ser públicas (`evaluaciones_de`, `unidades_cerradas`) porque `notas.py` las usa, y `formula.unidad_vigente` define la
  unidad vigente por calendario (la menor cuya fecha límite no venció). Documentos: `ARCHITECTURE.md`,
  `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Tarjeta 6.2 (RF-22 registro de notas, RF-47 Excel): el docente registra las notas de la unidad vigente y las descarga.

## Riesgo
Sin migraciones ni dependencias. Publicar la unidad, el bloqueo al vencer y el cierre del acta quedan para la 6.3: hasta
entonces ninguna ruta pone `publicada_en`. El front (misma tarjeta) necesita estas rutas para su pantalla.

## Corrección de hallazgos
- La unidad editable se define por calendario (regla 11), no por «no vencida ni publicada»: antes, con fechas reales, las cuatro
  unidades eran editables antes de vencer la U1. Publicar no cambia cuál es la vigente. `409` con «Solo se editan las notas de la
  unidad vigente si no está publicada.». La fórmula (6.1) no cambia.
- Título del changelog igual al del PR; regla 11 de `SYSTEM-DESIGN.md` reescrita.
