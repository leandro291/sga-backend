# feat: publicar unidad y cerrar acta (6.3, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/35
- **Spec:** Sin spec (decisión del director)

## Qué cambió
- `POST /api/v1/secciones/{seccion_id}/unidades/{numero}/publicar` (solo docente, sección suya): pone `publicada_en` en todas las
  evaluaciones de la unidad vigente por calendario y devuelve el mismo cuerpo que `GET …/notas`. Se puede publicar con notas
  faltantes: quedan en blanco y cuentan 0 en el promedio. `409` si no es la vigente, ya está publicada, venció, no tiene
  evaluaciones o la sección no tiene alumnos. Una transacción con `FOR UPDATE` sobre las unidades y una entrada de auditoría. No
  se puede deshacer desde la app.
- Acta: se crea sola al vencer la fecha límite de la U4 (`cerrada_por` nulo, `cerrada_en` el último día a las 23:59 de Lima) con
  una auditoría del sistema. Sin planificador es perezosa e idempotente: al arrancar la API y al leer o escribir notas.
- `GET` y `PUT …/notas`: suman `acta_cerrada`, `unidades[].publicada_en` y `unidades[].notas_faltantes` (entero: celdas alumno por
  evaluación sin nota de la unidad; el front lo usa para pedir confirmación antes de publicar).
- La unidad vigente se define por calendario (regla 11, ver #34): publicar antes del plazo solo hace visibles las notas y bloquea
  la unidad, pero no cambia cuál es la vigente ni abre la siguiente. El promedio cuenta 0 en las notas que faltan de una unidad
  publicada (`evaluacion/service.py`).
- Código nuevo en `evaluacion/actas.py` y `evaluacion/publicacion.py`; `formula.unidad_vigente`;
  `programacion.secciones_con_unidad_vencida`; `app/main.py` cierra las actas al arrancar sin impedir que la API suba si la BD
  no responde. Documentos: `ARCHITECTURE.md`, `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Tarjeta 6.3 (RF-22, RF-23, regla 6): el docente publica las notas de la unidad y, al vencer la U4, el acta se cierra.

## Riesgo
Sin migraciones ni dependencias. Apila sobre la 6.2 (PR #34, sin mezclar): la rama sale de `feature/registro-notas`. Publicar es
irreversible desde la app: despublicar y habilitar una unidad vencida son futuros. El acta es perezosa: las tarjetas 8.1 y 9.x deben
llamar `cerrar_actas_vencidas` o derivarla del calendario. Lo que ve el alumno es de la 8.1.

## Corrección de hallazgos
- «Unidad vigente» pasa de «la menor no cerrada» (publicar la U1 en la semana 2 dejaba la U2 editable) a la definida por calendario.
- Se quita la exigencia de unidad completa; `notas_faltantes` deja al front avisar cuántas faltan.
- Regla 11 de `SYSTEM-DESIGN.md` reescrita; el acta perezosa queda documentada en `ARCHITECTURE.md` y `SYSTEM-DESIGN.md`.
- Pruebas nuevas: unidad publicada con una evaluación sin nota (la que está cuenta, la que falta vale 0) y arranque de la API con la
  BD caída. `ARCHITECTURE.md` y `SYSTEM-DESIGN.md` mencionan el cierre de actas al arrancar y las unidades publicadas en el promedio.
