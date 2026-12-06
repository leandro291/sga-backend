# docs: modelo de datos

- **Fecha:** 2026-12-06
- **PR:** https://github.com/leandro291/sga-backend/pull/5
- **Spec:** 2026-12-06-modelo-datos.md

## Qué cambió
- `docs/MODELO-DATOS.md` (nuevo): convenciones, `erDiagram` de Mermaid con 33 tablas vigentes y 3 de fase futura
  (pagos con Stripe), tabla → módulo → origen, restricciones, 1FN a 3FN, lo que se calcula y archivos en Cloudinary.
- `docs/SYSTEM-DESIGN.md`: §5 enlaza el modelo y suma las entidades nuevas; §9 ya no lista las fechas.
- `docs/ARCHITECTURE.md`: qué guarda cada módulo y orden final de módulos en el contrato de §4.

## Por qué
La fase 1 crea las tablas y no había un modelo único.

## Riesgo
Ninguno: solo documentación.
