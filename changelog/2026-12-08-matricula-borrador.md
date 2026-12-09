# feat: matrícula, cursos habilitados y borrador

- **Fecha:** 2026-12-08
- **PR:** [#19](https://github.com/leandro291/sga-backend/pull/19) y [#20](https://github.com/leandro291/sga-backend/pull/20) (ajustes)
- **Spec:** 2026-12-08-matricula-borrador.md y 2026-12-08-matricula-ajustes.md

## Qué cambió
- `GET /api/v1/matricula` (solo estudiante): periodo que se matricula (el primero que empieza después de hoy), plazo,
  plan, sede, deuda, número y estado, y los cursos que puede matricular por ciclo y código (sin aprobar, con
  prerrequisitos aprobados, de su ciclo o anterior o electivos, y con sección en el periodo), con sus prerrequisitos,
  la elección `{seccion, grupo}` y sus secciones del periodo: libres, cupo, bloques propios y grupos (cada uno con
  libres, cupo y bloques). `404` «No hay un periodo de matrícula.».
- `PUT /api/v1/matricula` con `{"secciones": [{"seccion": int, "grupo": int | null}]}`: reemplaza el borrador (lo
  crea con número y ciclo si falta), guarda solo el grupo elegido (cambiar solo el grupo también cuenta) y audita
  `crear` o `actualizar` con `{"secciones": {antes, despues}}` en pares `[seccion, grupo]`, solo si cambió. `409` si
  está completada; `422` si una sección no está disponible, hay dos de un curso o el grupo no es de su sección o falta.
- Servicios nuevos: `planes_estudio` (`cursos_del_plan`, `nombre_plan`), `estructura_academica` (`nombre_sede`) y en
  `programacion` (`periodo_de_matricula`, `periodos_entre`, `secciones_de` con los bloques de cada grupo aparte,
  `cursos_de_secciones`).
- Seed 2027A: grupos de laboratorio 91G y 92G (ISEE601 01S, ISEE603 01S), práctica en grupos 90G y 91G (ISEE602 01S,
  ISEE605 01S) y el electivo ISEE8E1; cupo de grupo = 22 entre los grupos de su sección. Alejandra sigue en las mismas
  secciones y grupos.
- Pruebas: `tests/api/test_matricula.py` (lista de Alejandra, obligatorio de ciclo superior, prerrequisito pendiente,
  libres por sección y grupo, grupos de práctica, reemplazo y cambio de grupo con auditoría, grupo ajeno o que falta,
  errores, alumno sin matrícula y permisos) y una por servicio nuevo en `tests/modules/`.
- `ARCHITECTURE.md` §1 y §9, `CLAUDE.md` y `SYSTEM-DESIGN.md` §7 (qué se lista, plazo que no bloquea, libres/cupo,
  elección de sección y grupo) y §9 (grupos de 2027A y su cupo).
- `MODELO-DATOS.md`: la fila de `grupo` nombra los grupos del seed (90G y 02P en 2026B; 90G a 92G en 2027A).

## Por qué
Primera mitad de RF-16 y RF-20 (tarjeta 3.1): el estudiante ve los cursos que puede matricular, elige sección y grupo
y guarda su elección como borrador. Los ajustes del director (8 dic) ocultan lo que no se puede matricular y muestran
los cupos libres. La validación completa y «Completar matrícula» son de la 3.2.

## Riesgo
«Aprobado» no mira notas: los cursos de 2026B cuentan como aprobados aunque se desaprueben. Dos matrículas nuevas a
la vez pueden chocar en el `UNIQUE` de `numero` (hoy un `500`; basta con reintentar). Sin migraciones. Correr el seed
vacía la base y cambia los ids: repetir `app.seed.clerk`. Los specs de la 3.2 quedan viejos en la forma del `PUT` y
en los grupos, y se ajustan después.
