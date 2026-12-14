# feat: alumnos avanzados (ciclo 5) entre los compañeros registrados

- **Fecha:** 2026-12-14
- **PR:** https://github.com/leandro291/sga-backend/pull/67
- **Spec:** 2026-12-14-alumnos-avanzados.md

## Qué cambió
- `python -m app.seed.avanzados <csv>`: convierte a hasta 4 estudiantes con cuenta que están en ciclo 1 de 2026B en
  alumnos de ciclo 5. Les da 4 periodos aprobados (2024B a 2026A, 26 cursos con notas ≥ 11 y su deuda de matrícula
  pagada), la matrícula de ciclo 5 en 2026B (sin notas) y la deuda de 2026B pagada; pasa su plan a 2023 y su ingreso
  a 2024B (el código no cambia). Crea o reutiliza los 4 periodos pasados y 31 secciones (26 + 5). Se puede repetir.
  Lee solo la columna `correo` de un CSV fuera de git, no toca Clerk, Stripe ni Cloudinary, y solo imprime conteos.
- `python -m app.seed.avanzados --borrar <csv>`: borra a la persona completa (matrículas, notas, marcas, constancias,
  deudas, pagos, `usuario`, estudiante y persona) e informa cuántas tenían cliente en Stripe; la estructura queda.
- `produccion.matricular` recibe `ciclo` y `sufijo` (por defecto no cambia nada); `datos.NIVELES` y `datos.SIN_CURSAR`.
- Pruebas en `tests/seed/test_avanzados.py` con correos ficticios. Documentos: `SETUP.md` (§7, «Alumnos avanzados») y
  `ARCHITECTURE.md`.

## Por qué
Dar historial (calificaciones, plan académico, orden de mérito, deudas y pagos) a los compañeros que ya tienen cuenta,
sin crear alumnos ficticios nuevos.

## Riesgo
Escribe en la base y destruye la matrícula 2026B de ciclo 1 de cada alumno convertido (con su nota suelta, asistencia y
constancia): no se recupera. Se niega sin escribir si algo no cuadra. Sin endpoints, tablas ni migraciones.
