# feat: pagos con Stripe en modo prueba (3.6 y 10.1, backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/45
- **Spec:** 2026-12-13-pagos-stripe-back.md

## Qué cambió
- Módulo `pagos` con las tablas `concepto_pago`, `deuda` y `pago`, y `persona.stripe_customer_id`. Se borra
  `estudiante.deuda_pendiente`: debe quien tiene una deuda sin un pago `succeeded`.
- `GET /api/v1/estudiante/deuda` suma `pendientes` y `pagos`; `deuda_pendiente` se mantiene.
- Nuevos: `POST /api/v1/estudiante/deudas/{deuda_id}/pagar` (página de Stripe Checkout) y `POST /api/v1/pagos/webhook`
  (firma verificada; registra el pago una sola vez y lo audita).
- `app/core/pasarela.py`, dependencia `stripe[async]` y variables `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` y
  `PAGOS_URL_RETORNO`. Sin las claves de prueba, «Pagar» y el webhook responden `503`.
- Seed: tres conceptos, la deuda 2027A de los 90 (deben 9 y Alejandra) y sus seis pagos anteriores.
- Documentos: `SETUP.md` («Pagos con Stripe»), `SYSTEM-DESIGN.md`, `ARCHITECTURE.md`, `MODELO-DATOS.md` y `CLAUDE.md`.

## Por qué
RF-35: el estudiante paga su deuda en la página de Stripe y la deuda se actualiza sola con el aviso.

## Riesgo
La migración borra una columna: tras el merge, `alembic upgrade head`, `app.seed` (vacía la base), `app.seed.clerk` y
`app.seed.cloudinary`. Sin volver a sembrar nadie debe nada. Se usa `allowed_payment_method_types` porque la API del SDK
17.1.0 ya no acepta `payment_method_types`. Sin verificar contra Stripe de verdad: un cobro de prueba en soles.
