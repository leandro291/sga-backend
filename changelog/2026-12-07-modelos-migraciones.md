# feat: agrega los modelos y la migración inicial

- **Fecha:** 2026-12-07
- **PR:** https://github.com/leandro291/sga-backend/pull/8
- **Spec:** 2026-12-07-modelos-migraciones.md (tarjeta 0.4)

## Qué cambió
- `MODELO-DATOS.md` y `SYSTEM-DESIGN.md`: resueltos los pendientes de modelo. `evento_calendario` suma el tipo
  `fin_unidad` (sin `cierre_actas`) y `unidad_numero`; `acta.cerrada_por` y `auditoria.usuario_id` opcionales (nulo =
  el sistema); `unidad.numero` de 1 a 4; `evaluacion.unidad_numero` obligatoria; periodos `AAAAX` con A o B. Sin
  publicación automática: solo el docente publica y una unidad en blanco cuenta 0 en el promedio final. Habilitar
  una unidad vencida y el ciclo de verano, a futuro.
- `app/core/db.py`: `Base` con convención de nombres (`ix`, `uq`, `ck`, `fk`, `pk`), `int` → `BIGINT` y
  `datetime` → `timestamptz`.
- `app/modules/`: los 9 módulos con `models.py` y las 31 tablas vigentes; FK en texto, sin `relationship()`.
- Migración inicial autogenerada y revisada; `env.py` registra los modelos y activa
  `alembic.ext.checkconstraint_byname`; `alembic.ini` pasa ruff por cada migración nueva.
- import-linter: contratos de capas (sin `app.seed` hasta la 0.5) y de módulos.
- `tests/test_migracion.py` (CHECK de nota, unidad y `fin_unidad`); el CI sube, baja y sube la migración y corre
  `alembic check` antes de `pytest`.

## Por qué
Es la base del seed (0.5) y de todo requisito que guarda datos.

## Riesgo
`pytest` necesita la BD migrada (`alembic upgrade head`). `alembic check` compara los CHECK solo por nombre. Las FK en
texto no las vigila import-linter. La fase futura de pagos queda fuera de la migración.
