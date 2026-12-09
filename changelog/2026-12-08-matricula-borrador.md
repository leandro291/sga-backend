# feat: matrícula, cursos habilitados y borrador

- **Fecha:** 2026-12-08
- **PR:** [#19](https://github.com/leandro291/sga-backend/pull/19)
- **Spec:** 2026-12-08-matricula-borrador.md

## Qué cambió
- `GET /api/v1/matricula` (solo estudiante): periodo que se matricula (el primero que empieza después de hoy), plazo,
  plan, sede, deuda, número y estado, y todos los cursos del plan sin aprobar por ciclo y código, con sus
  prerrequisitos, si está habilitado, la sección elegida y sus secciones del periodo (ocupados, cupo y bloques).
  `404` «No hay un periodo de matrícula.».
- `PUT /api/v1/matricula` con `{"secciones": [int]}`: reemplaza el borrador (lo crea con número y ciclo si falta),
  cada sección entra con todos sus grupos y se audita `crear` o `actualizar` con `{"secciones": {antes, despues}}`
  solo si cambió. `409` si está completada; `422` si una sección no está disponible o hay dos de un curso.
- Servicios nuevos: `planes_estudio` (`cursos_del_plan`, `nombre_plan`), `estructura_academica` (`nombre_sede`) y en
  `programacion` (`periodo_de_matricula`, `periodos_entre`, `secciones_de`, `cursos_de_secciones`).
- Pruebas: `tests/api/test_matricula.py` (lista de Alejandra, prerrequisito pendiente, reemplazo con grupo y
  auditoría, errores, alumno sin matrícula y permisos) y una por servicio nuevo en `tests/modules/`.
- `ARCHITECTURE.md` §1 y §9, `CLAUDE.md` y `SYSTEM-DESIGN.md` §7 (qué se lista, plazo que no bloquea, grupo automático).

## Por qué
Primera mitad de RF-16 y RF-20 (tarjeta 3.1): el estudiante ve sus cursos habilitados y guarda su elección como
borrador. La validación completa y «Completar matrícula» son de la 3.2.

## Riesgo
«Aprobado» no mira notas: los cursos de 2026B cuentan como aprobados aunque se desaprueben. Dos matrículas nuevas a
la vez pueden chocar en el `UNIQUE` de `numero` (hoy un `500`; basta con reintentar). Sin migraciones.
