# feat: agrega el seed de datos ficticios

- **Fecha:** 2026-12-07
- **PR:** https://github.com/leandro291/sga-backend/pull/9
- **Spec:** 2026-12-07-seed-datos.md (tarjeta 0.5)

## Qué cambió
- `app/seed/`: `uv run python -m app.seed` vacía las 31 tablas (`TRUNCATE … RESTART IDENTITY CASCADE`) y las
  recarga en una sola transacción, con una semilla fija y sin Faker: los `id` salen iguales en cada corrida. Carga la
  estructura (UNAC, facultad, escuela, sede Callao y 36 aulas), los planes 2019, 2023 y 2026 (196 cursos, prerrequisitos
  y equivalencias), los periodos de 2024B a 2027A con 8 eventos de calendario cada uno, 12 docentes, 90 estudiantes,
  144 secciones con sus grupos y horarios, matrículas, unidades, notas, actas y unas 65 000 filas de asistencia.
  Lo que muestra el lienzo sale fijo (Alejandra Quispe, el Dr. Villanueva, la semana 14 de 2026B); no crea `usuario` ni
  `usuario_rol` (0.6).
- `FECHA_DEMO` (`.env.example`) y `hoy()` en `app/core/fecha.py`: el día que la demo toma como «hoy». `Settings` usa
  `env_ignore_empty` para que `FECHA_DEMO=` vacío cuente como ausente. El seed se detiene antes de vaciar la BD si
  «hoy» no cae en 2026B.
- pytest usa `sga_test`: `tests/conftest.py` cambia `sga` por `sga_test`, fija `FECHA_DEMO`, se niega a correr si el
  engine no apunta a una base `_test` y migra a `head`. El CI usa una base llamada `sga_test`.
- import-linter: la capa de arriba pasa a `app.main | app.seed` y se quita la salvedad.
- Pruebas: el seed corre dos veces sin duplicar, regla 9 (estudiante o docente), reglas de los datos (cruces, cupos,
  créditos, prerrequisitos, EP en U2 y EF en U4, unidades vencidas publicadas) y `hoy()` con `FECHA_DEMO`.
- Documentos: `ARCHITECTURE.md` (§1, §3, §4, §5, §8), `SETUP.md` (§3, §6 a §9), `SYSTEM-DESIGN.md` §9 y `CLAUDE.md`.

## Por qué
Las tablas existían vacías. Las pantallas y los servicios de las fases siguientes necesitan datos coherentes con las
reglas 1 a 11, y la 0.6 (Clerk) necesita personas con un `id` estable.

## Riesgo
El seed borra toda la base: es solo para desarrollo y demo (pytest usa `sga_test`). En la 0.6, recargar borra
`usuario` por el `CASCADE`; como los `id` no cambian, se vuelven a crear. Con `FECHA_DEMO` vacío, el seed deja de
servir pasado el 19-12-2026. Tiempos: el seed tarda unos 4 s y pytest unos 15 s. Alejandra deja de coincidir con el
lienzo en 2025B y 2026A (máximo de 22 créditos, decisión 17).
