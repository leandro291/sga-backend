# fix: la API se reconecta cuando la base cierra las conexiones del pool

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/49
- **Spec:** build normal (sin spec)

## Qué cambió
- `app/core/db.py`: el engine usa `pool_pre_ping=True`, así que cada conexión se prueba al tomarla del pool y, si está
  muerta, se abre otra.
- `tests/core/test_db.py`: cierra con `pg_terminate_backend` la conexión del pool y comprueba que la siguiente consulta
  funciona.
- Documentos: `SETUP.md` (sección «Base en Neon») y `ARCHITECTURE.md`.

## Por qué
La base pasa a Neon, que suspende el cómputo sin actividad y cierra las conexiones: la primera petición podía fallar con
«InterfaceError: connection is closed» (con asyncpg).

## Riesgo
Bajo: una consulta mínima más al tomar cada conexión. No cubre una conexión que se corte a mitad de una transacción. Sin
probar contra Neon (se probó con PostgreSQL local). Sin migraciones ni dependencias.
