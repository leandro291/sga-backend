# feat: agrega el servicio de auditoría

- **Fecha:** 2026-12-08
- **PR:** https://github.com/leandro291/sga-backend/pull/11
- **Spec:** 2026-12-08-auditoria.md (tarjeta 0.10)

## Qué cambió
- `app/modules/auditoria/service.py`: `registrar(session, *, usuario_id, accion, tabla, registro_id, cambios)` agrega
  una entrada con un `insert` en la transacción del llamador, sin `commit` ni `flush`; `ocurrido_en` lo pone la BD con
  `now()`. `Cambio` (`TypedDict`) tipa `cambios` como `{campo: {antes, despues}}`.
- Prueba: la entrada se guarda con sus valores y desaparece con el `rollback` del llamador
  (`tests/modules/auditoria/test_auditoria.py`).
- Documentos: `ARCHITECTURE.md` (§3, la convención; §8), `MODELO-DATOS.md` (§5, el formato de `cambios`) y `CLAUDE.md`.

## Por qué
RF-04 pide auditar las acciones sensibles: quién, cuándo y qué cambió. La matrícula (3.2), la excepción de deuda (10.2)
y las notas (6.x) llamarán a `registrar` con su misma sesión, así el cambio y su entrada se guardan juntos o ninguno.

## Riesgo
Un llamador que pase un `Decimal` o una fecha en `cambios` recibe `TypeError` al ejecutar (está en el docstring y en
MODELO-DATOS). Sin llamadores, la función no protege nada hasta la 3.2. Sin índices: leer el historial de un registro
recorre toda la tabla; el índice `(tabla, registro_id)` llega con la lectura.
