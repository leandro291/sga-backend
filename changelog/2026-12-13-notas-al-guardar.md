# feat: el alumno ve la nota al guardarla

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/63
- **Spec:** 2026-12-13-notas-al-guardar.md

## Qué cambió
- Se elimina `POST /api/v1/secciones/{id}/unidades/{n}/publicar`. El docente edita la unidad vigente hasta su fecha
  límite, ese día incluido; guardar no bloquea nada.
- En una unidad vencida las notas guardadas cuentan y las que faltan valen 0. La fórmula se cierra solo por fecha.
- `GET …/notas`: `unidades[]` queda `{numero, limite, vencida}`.
- `GET /estudiante/calificaciones`: `unidades[]` queda `{numero, nota, vencida, limite}` y `evaluaciones[]` suma `nota`.
- `evaluacion.publicada_en` queda sin uso, sin migración.

## Por qué
El director pidió que las notas se actualicen apenas se guardan, sin botón «Publicar».

## Riesgo
Cambia el contrato: desplegar back y front juntos. Al desplegar, las notas ya guardadas se ven sin hacer nada, y un
error de tecleo se ve al instante (se corrige hasta el plazo).
