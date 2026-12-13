# feat: el rol se define en Clerk y el registro se crea solo en el primer ingreso

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/54
- **Spec:** 2026-12-13-rol-en-clerk.md

## Qué cambió
- `GET /api/v1/yo` crea, en el primer ingreso, la persona, su subtipo (`estudiante` o `docente`), su `usuario` y su
  `usuario_rol` a partir del claim `rol` (metadata pública de Clerk). Es el único endpoint que escribe: `usuario_actual`
  nunca crea. Sin endpoints ni migraciones nuevos.
- Claims nuevos del token: `rol`, `email`, `email_verified`, `nombres` y `apellidos` (además de `external_id`).
- `usuario_actual` tiene dos caminos: con `external_id` numérico, como hasta ahora (si trae `rol`, debe ser el de la base);
  sin `external_id`, busca por `sub` y exige un `rol` válido igual al de la base. Las cuentas actuales siguen entrando.
- Alta: exige `email_verified` y correo `@unac.edu.pe`; toma `pg_advisory_xact_lock`, relee por `sub`, rechaza con `403`
  un correo que ya es de una persona y crea todo en una transacción con un solo `commit`. Sin periodo en curso, `503` solo para el estudiante (el docente no usa el periodo y entra).
  El correo debe ser ASCII (el signo Kelvin daba otro correo al pasar a minúsculas) y nombres y apellidos se recortan a 100.
  Un carácter de control (como `\x00`) o un sustituto suelto en `nombres` o `apellidos` da `403` genérico (antes, `500` al insertar).
  `nombre_completo` ya no deja un espacio final si falta el materno.
  Estudiante: plan vigente más reciente (2026), sede Callao, ingreso en el periodo en curso, código `AA15210NNN` desde el
  `301`, sin matrícula. Docente: grado `Lic.` y el departamento de la estructura, sin secciones.
- `organizacion_raiz` pasa a `estructura_academica.service` (`app.seed.clerk` la sigue exponiendo) y se suman
  `departamento_id`, `sede_id` y `planes_estudio.plan_vigente_reciente`.
- Documentos: `SETUP.md` (claims del paso 6, «Dar de alta a alguien con rol», «Borrar a un invitado» con variante
  docente), `ARCHITECTURE.md` §6, `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
El director da de alta a estudiantes y docentes escribiendo el rol en Clerk, sin CSV ni comandos (RF-01, RF-02).

## Riesgo
Seguridad: es código de quién entra. Cubierto sin red: rol ausente o inválido, correo no verificado o ajeno, correo de una
persona existente, rol revocado o cambiado, ambos roles, doble ingreso y sin periodo. El director debe actualizar el
session token en Clerk **antes** de desplegar. Las cuentas sin `rol` siguen por `external_id` (camino a retirar cuando
todas tengan la metadata). Un estudiante nuevo no puede matricularse hasta que exista el periodo de matrícula siguiente.
