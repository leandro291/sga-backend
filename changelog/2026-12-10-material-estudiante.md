# feat: sílabo y material del estudiante (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/31
- **Spec:** 2026-12-10-material-estudiante.md

## Qué cambió
- `GET /api/v1/estudiante/material` (solo estudiante, sin parámetros): las secciones de su matrícula completada del
  periodo en curso, cada una con su docente, sílabo, unidades y 16 semanas. Sin periodo en curso, `periodo: null`; con
  matrícula en borrador o sin matrícula, `secciones: []`.
- Servicios nuevos: `matricula.secciones_matriculadas` y `evaluacion.material_del_estudiante`. El armado de secciones de
  `material_del_docente` pasó a una función común; su respuesta no cambia.
- Pruebas en `tests/api/test_estudiante_material.py`. Documentos: `ARCHITECTURE.md` y `SYSTEM-DESIGN.md`.

## Por qué
Tarjeta 4.3 (RF-37, RF-38 y RF-02): la alumna descarga el sílabo y ve el material que publica su docente.

## Riesgo
Sin tablas, migraciones ni dependencias. Las URL de descarga son firmadas y no vencen (decidido en la 0.13).
