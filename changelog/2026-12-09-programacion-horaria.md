# feat: Programación Horaria del estudiante (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/27
- **Spec:** 2026-12-09-programacion-horaria.md

## Qué cambió
- `GET /api/v1/estudiante/horario/excel` (solo estudiante, sin parámetros): `Horario_{periodo}.xlsx` del periodo en
  curso, una fila por clase, por día y hora (Día, Inicio, Fin, Código, Curso, Sección, Grupo, Tipo, Aula y Docente).
  Sin matrícula completada en un periodo en curso, `404`.
- `matricula` suma `horario_xlsx`, sobre `cursos_del_estudiante` y `generar_xlsx`.
- Pruebas: archivo con sus columnas y las 10 clases del seed en orden, `404` sin periodo en curso y permisos.
- `SYSTEM-DESIGN.md` §7 y `ARCHITECTURE.md`.

## Por qué
Tarjeta 4.2 (RF-13, RF-47): el alumno baja su horario en Excel.

## Riesgo
Sin migraciones, cambios de seed ni dependencias. Puede dar conflictos al mergear `feature/deudas-pagos`
(`app/api/router.py`, `matricula/service.py` y documentos).
