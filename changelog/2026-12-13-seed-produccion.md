# feat: seed de producción con docentes, cursos del ciclo 1 y estudiantes reales

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/46
- **Spec:** 2026-12-13-seed-produccion.md

## Qué cambió
- `python -m app.seed.produccion --inicio AAAA-MM-DD [--docentes]`: seed que no vacía la base (se niega si hay personas o
  periodos). Deja estructura, un periodo en curso, 4 docentes, 7 secciones del ciclo 1 sin cruces, 70 estudiantes
  ficticios (`2615210101`–`2615210170`, 10 distintos por curso) con su matrícula, 4 unidades y la fórmula general por
  sección. Sin notas, asistencia, actas ni deudas.
- `python -m app.seed.reales <csv>`: da de alta hasta 12 estudiantes reales (`@unac.edu.pe`) con matrícula en las 7
  secciones, la deuda del derecho de matrícula y su cuenta de Clerk sin contraseña. Se detiene si el correo es de un
  ficticio o el cupo de 22 se llena. El CSV queda fuera de git (`*.csv` en `.gitignore`).
- `app.seed.clerk --docentes` (cuentas de todos los docentes, usuario `100001`…) y `app.seed.cloudinary --todas`
  (sílabo genérico en todas las secciones del periodo). `asegurar_cuenta` sale de `clerk.main`.
- `ENTORNO` (`desarrollo` por defecto, `produccion`) en `Settings` y `.env.example`: con `produccion`, `app.seed`
  (que vacía la base) se niega a correr; la guarda está en `sembrar()`, así que la tiene cualquier llamador.
- Refactor sin cambio de datos: `estructura.cargar` recibe los periodos; `programacion.insertar` inserta secciones,
  grupos y horarios; `subir_silabos` recibe las secciones. El demo carga lo mismo (mismo volcado de datos).
- `FECHA_DEMO` y el seed de producción: una variable exportada vacía se ignora (`env_ignore_empty`) y gana el `.env`;
  `SETUP.md` y el mensaje de `produccion.py` piden comentar o borrar la línea del `.env`, o exportar la fecha de hoy.
- Documentos: `SETUP.md` («Probar el seed sin tocar el demo»), `CLAUDE.md`, `ARCHITECTURE.md` y `SYSTEM-DESIGN.md`.

## Por qué
Probar la aplicación con datos que parezcan de uso real, no con el historial inventado del demo.

## Riesgo
`--docentes` y los reales escriben en el Clerk de desarrollo, que comparte el demo: nunca tocan una cuenta que ya exista
con ese `external_id` y otro correo (`--docentes` la salta con un aviso; los reales se detienen). La cuenta del Dr.
Villanueva (persona 1 en ambas bases, con `DEMO_CORREO_DOCENTE`) se salta: en producción se prueba con `100002`–`100004`.
Sin verificar contra Clerk ni Cloudinary de verdad (en pruebas, dobles).
