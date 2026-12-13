# feat: deudas y pagos simulados (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/25
- **Spec:** 2026-12-09-deudas-pagos.md

## Qué cambió
- `GET /api/v1/estudiante/deuda` (solo estudiante): `{"deuda_pendiente": true | false}`; `401` sin token, `403` si no es estudiante.
- El seed deja a Alejandra Quispe (2415210318) sin deuda; siguen con deuda 9 de 90 estudiantes. Los `id` no cambian.
- Pruebas: fixture `fijar_deuda`; la matrícula y el inicio fijan la deuda en vez de depender del seed.
- Documentos: `docs/SYSTEM-DESIGN.md`, `docs/ARCHITECTURE.md` (servicio, esquema, fixture y prueba nuevos), `CLAUDE.md` y `SETUP` (SQL para ver el caso con deuda).

## Por qué
Tarjeta 3.5: la ventana «Deudas y pagos» necesita saber si el estudiante debe, sin atarse a la portada ni a un periodo.

## Riesgo
Bajo: cambia el dato del seed. Re-sembrar es opcional: la base `sga` ya tiene a Alejandra sin deuda (UPDATE del 9 dic) y
las pruebas pasan con el seed viejo o el nuevo.
