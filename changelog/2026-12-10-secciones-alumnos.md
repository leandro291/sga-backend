# feat: secciones y alumnos del docente (backend)

- **Fecha:** 2026-12-10
- **PR:** https://github.com/leandro291/sga-backend/pull/30
- **Spec:** 2026-12-10-secciones-alumnos-back.md

## Qué cambió
- `GET /api/v1/docente/secciones` (solo docente): sus secciones del periodo en curso con alumnos (matrícula `completado`)
  y días de clase. Sin periodo en curso, `200` con `periodo: null`.
- `GET /api/v1/secciones/{seccion_id}/alumnos` (solo docente): alumnos de una sección suya con la nota de U1 a U4, el
  promedio (entero, mitad hacia arriba), las faltas y el % de asistencia sobre las sesiones programadas, más el resumen.
  Sección ajena o inexistente, `403`; id no numérico o fuera de 1 a 2^63 - 1, `422`. Solo lectura: sin tablas ni migraciones.
- `app/api/docente.py` une la nota (`evaluacion`) y las faltas (`asistencia`) por `detalle_id`: los dos módulos están en la
  misma fila de capas y no se importan.
- Servicios nuevos: `programacion` (`seccion_del_docente`, `dias_de_secciones`, `bloques_por_seccion`, `fechas_limite`),
  `matricula` (`alumnos_de_seccion`, `contar_alumnos`), `identidad` (`nombres_con_apellidos`), `evaluacion`
  (`selector_de_secciones`, `alumnos_con_notas`) y el módulo `asistencia` (`asistencia_de_seccion`).
- Refactor (`bdf5d8b`): `_exige_seccion_propia` de la 7.2 se eliminó; sus tres usos (`_material_propio`, `subir_material`,
  `agregar_enlace`) llaman a `seccion_del_docente`. Es la misma comprobación con otro nombre.
- Pruebas por servicio y por endpoint (incluidas las mitades del redondeo del promedio y del parcial, y el orden sin tildes); fixtures `villanueva` y `secciones_2026b`. Documentos: `ARCHITECTURE.md` §1, §2, §3,
  §9 y §10, `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Tarjeta 5.2 (RF-24 notas y promedio, RF-26 asistencia, RF-37 carga académica): el docente elige una de sus secciones y ve a
sus alumnos con notas, promedio, faltas y asistencia.

## Riesgo
Sin migraciones ni dependencias. La 7.2 ya está en `develop` (PR #29) y la rama está rebasada sobre `origin/develop`. La 5.1
(portada del docente, PR #28 abierto) tocará `programacion/service.py` y `secciones_del_docente`: quien entre segundo rebasa.
La fórmula editable (lista 6) cambiará la nota de unidad con pesos desiguales.
