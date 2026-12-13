# feat: matrícula congelada hasta cerrar el periodo en curso (backend)

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/47
- **Spec:** 2026-12-13-matricula-congelada.md

## Qué cambió
- `GET /api/v1/matricula`: campo nuevo `habilita_desde` (`date | null`). Con fecha, la matrícula está congelada: devuelve la
  matrícula completada del periodo en curso (solo sus cursos, con su sección y grupo) hasta el día siguiente a la fecha
  límite de la U4. Aunque no haya periodo siguiente, responde `200`.
- `PUT /api/v1/matricula` y `POST /api/v1/matricula/completar`: `409` si está congelada, antes de cualquier otra revisión.
- «Aprobado» en Matrícula pasa a ser nota final ≥ 11 publicada (regla 10, la de Plan académico), no «matrícula completada de
  otro periodo». Un curso desaprobado se vuelve a ofrecer y no habilita a sus dependientes.
- `evaluacion.avance.acceso_a_matricula` da el `Acceso` que el router pasa a `matricula.service` (`matricula` no importa
  `evaluacion`). `programacion.periodo_de_matricula` acepta un `periodo_id`.
- Documentos: `SYSTEM-DESIGN.md`, `ARCHITECTURE.md`, `CLAUDE.md` y `SETUP.md` (`FECHA_DEMO=2026-12-19` para ver 2027A).

## Por qué
El estudiante matriculado no sabe aún si aprobó: no se matricula en el siguiente periodo hasta que se publique el actual.

## Riesgo
Medio. Con `FECHA_DEMO=2026-12-19` Alejandra tiene ISEE501, 502 y 504 desaprobados: su lista 2027A pierde ISEE602, 603 y 605 y
el borrador 2027A del seed (con 602 y 603) no se puede matricular sin cambiarlo. Con la U4 sin fecha, un periodo no se congela.
Sin migraciones ni dependencias; el schema OpenAPI cambia de forma aditiva.
