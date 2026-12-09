# feat: página pública de verificación de la constancia (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/24
- **Spec:** 2026-12-09-verificar-constancia.md

## Qué cambió
- `GET /api/v1/verificar/{codigo}`: un código con byte nulo (`%00`) responde `404` «No existe un documento con ese
  código.» en vez de `500` (Postgres rechaza el NUL en el `WHERE`). Mismo arreglo que `periodo_por_codigo` (`16ac3c2`).
- Prueba nueva en `tests/api/test_verificar.py`. La forma de la respuesta no cambia.

## Por qué
Tarjeta 3.4: el endpoint es público y lo abre quien escanea el QR; no debe dar `500` con un código mal formado.

## Riesgo
Ninguno: solo cambia un caso que antes fallaba.
