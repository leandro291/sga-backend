# feat: publicar unidad y cerrar acta (6.3, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/35
- **Spec:** 2026-12-11-publicar-notas.md

## Qué cambió
- `POST /api/v1/secciones/{seccion_id}/unidades/{numero}/publicar` (solo docente, sección suya): pone `publicada_en` en todas las
  evaluaciones de la unidad vigente y devuelve el mismo cuerpo que `GET …/notas`. `409` si no es la vigente, ya está publicada o
  venció, no tiene evaluaciones, la sección no tiene alumnos o faltan notas. Una transacción con `FOR UPDATE` sobre las unidades y
  una entrada de auditoría. No se puede deshacer desde la app.
- Acta: se crea sola al vencer la fecha límite de la U4 (`cerrada_por` nulo, `cerrada_en` el último día a las 23:59 de Lima) con
  una auditoría del sistema. Sin planificador es perezosa e idempotente: al arrancar la API y al leer o escribir notas.
- `GET` y `PUT …/notas`: suman `acta_cerrada` y `unidades[].publicada_en`.
- **Corrección de la 6.2:** `editable` era «unidad no vencida ni publicada» y, con fechas reales, las cuatro unidades lo eran
  antes de que venciera la U1. Ahora solo la unidad vigente (la menor no cerrada) es editable (regla 11); editar otra da `409`
  «Solo se pueden cambiar las notas de la unidad vigente.». La fórmula (6.1) no cambia.
- Código nuevo en `evaluacion/actas.py` y `evaluacion/publicacion.py`; `formula.unidad_vigente`;
  `programacion.secciones_con_unidad_vencida`; `app/main.py` cierra las actas al arrancar sin impedir que la API suba si la BD
  no responde. Documentos: `ARCHITECTURE.md`, `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Tarjeta 6.3 (RF-22, RF-23, regla 6): el docente publica las notas de la unidad y, al vencer la U4, el acta se cierra.

## Riesgo
Sin migraciones ni dependencias. Apila sobre la 6.2 (PR #34, sin mezclar): la rama sale de `feature/registro-notas`. Cambia el
contrato de `editable` de la 6.2. Publicar es irreversible desde la app: despublicar y habilitar una unidad vencida son futuros.
Lo que ve el alumno es de la 8.1.
