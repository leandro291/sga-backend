# feat: grupo y enlace de clase en la portada del docente (5.3, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/36
- **Spec:** sin spec (corrección de hallazgos del reviewer; historial en este changelog)

## Qué cambió
- `GET /api/v1/docente/inicio`: cada sección suma `enlace_clase` (su aula virtual, `null` si no tiene) y cada bloque suma
  `grupo` (el código del grupo, p. ej. `90G`; `null` en los bloques de la sección). Cambio aditivo: nada existente cambia.
- Pruebas: el grupo de cada bloque (Física II 03S: teoría sin grupo, laboratorio `90G`), la sección con y sin enlace y la forma
  de la respuesta. Documentos: `SYSTEM-DESIGN.md` §7.

## Por qué
Tarjeta 5.3 (RF-12, RF-37): la pantalla «Programación Horaria» del docente muestra el grupo de cada clase y su «Clase virtual».
El resto de la pantalla sale de lo que ya entrega la portada (5.1) y de `GET /api/v1/docente/secciones` (5.2).

## Riesgo
Sin migraciones, dependencias ni cambios del seed. Los clientes que ya leen la portada ignoran los campos nuevos; el front
regenera `schema.d.ts`. En el seed ninguna sección de Villanueva tiene enlace, así que «Clase virtual» sale «Sin enlace».
