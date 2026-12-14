# feat: el estudiante nuevo se matricula en el periodo que corresponde a la fecha (backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/59
- **Spec:** 2026-12-13-matricula-segun-fecha.md

## Qué cambió
- El estudiante nuevo (sin ninguna matrícula `completado`) ingresa y se matricula en el periodo en curso y, en
  vacaciones, en el siguiente (`programacion.periodo_de_ingreso`). Los demás siguen matriculando el siguiente.
- Alcanza a `GET /yo` (ingreso, código y deuda), `GET`/`PUT /matricula`, `POST /matricula/completar` (responde el periodo
  matriculado) y `siguiente` de `GET /estudiante/inicio`. Sin rutas, campos, códigos ni migraciones nuevos.
- La deuda vence al cerrar el plazo o, si ya pasó, 7 días después del alta.
- Documentos: `SYSTEM-DESIGN.md`, `ARCHITECTURE.md` y `SETUP.md` (cuándo sembrar cada periodo y pasos del director).

## Por qué
El nuevo iba siempre al periodo siguiente y no veía cursos, horario ni material hasta que empezara (RF-16, RF-35).

## Riesgo
Toca dinero (vencimiento de la deuda) y en qué periodo se matricula. Cubierto sin red. Entrar después de la U2 de un
periodo ya no permite aprobarlo. En producción faltan los pasos del director (`SETUP.md`, «Pasar a la matrícula según la
fecha»).
