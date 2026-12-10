# feat: secciones y alumnos del docente (backend)

- **Fecha:** 2026-12-10
- **PR:** pendiente
- **Spec:** 2026-12-10-secciones-alumnos-back.md

## Qué cambió
- `GET /api/v1/docente/secciones` (solo docente): sus secciones del periodo en curso con alumnos (matrícula `completado`)
  y días de clase. Sin periodo en curso, `200` con `periodo: null`.
- `GET /api/v1/secciones/{seccion_id}/alumnos` (solo docente): alumnos de una sección suya con la nota de U1 a U4, el
  promedio (entero, mitad hacia arriba), las faltas y el % de asistencia sobre las sesiones programadas, más el resumen.
  Sección ajena o inexistente, `403`; id no numérico o fuera de 1 a 2^63 - 1, `422` (antes un id mayor que int64 daba `500`). Solo lectura: sin tablas ni migraciones.
- `app/api/docente.py` une la nota (`evaluacion`) y las faltas (`asistencia`) por `detalle_id`: los dos módulos están en la
  misma fila de capas y no se importan.
- Servicios nuevos: `programacion` (`seccion_del_docente`, `dias_de_secciones`, `bloques_por_seccion`, `fechas_limite`),
  `matricula` (`alumnos_de_seccion`, `contar_alumnos`), `identidad` (`nombres_con_apellidos`), `evaluacion`
  (`selector_de_secciones`, `alumnos_con_notas`) y el módulo `asistencia` (`asistencia_de_seccion`).
- Pruebas por servicio y por endpoint (incluidas las mitades del redondeo del promedio y del parcial, y el orden sin tildes); fixtures `villanueva` y `secciones_2026b`. Documentos: `ARCHITECTURE.md` §1, §2, §3,
  §9 y §10, `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Tarjeta 5.2 (RF-24 notas y promedio, RF-26 asistencia, RF-37 carga académica): el docente elige una de sus secciones y ve a
sus alumnos con notas, promedio, faltas y asistencia.

## Riesgo
Sin migraciones ni dependencias. La rama está apilada sobre `feature/material-clase` (7.2, `459eb07`): el PR espera a que
esa se fusione y se rebasa con `git rebase --onto origin/develop 459eb07`. Conflictos probables: `app/api/router.py`,
`programacion/{service,schemas}.py`, `evaluacion/{service,schemas}.py` y los documentos. La fórmula editable (lista 6)
cambiará la nota de unidad con pesos desiguales.
