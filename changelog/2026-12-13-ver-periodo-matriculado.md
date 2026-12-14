# fix: quien se matriculó en el próximo periodo ya ve sus cursos

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/61
- **Spec:** build normal

## Qué cambió
- Sin matrícula completada en el periodo en curso (o en vacaciones), «Mis Cursos», horario y su Excel, material,
  asistencia y calificaciones muestran el próximo periodo ya matriculado (`matricula.service.periodo_visible`).
- Ese periodo sale con `estado` `en_curso` aunque no haya empezado. Con matrícula en curso, nada cambia.

## Por qué
En producción, quien quedó matriculado en 2027A no veía ningún curso hasta el 29-03-2027.

## Riesgo
Bajo: solo lectura, sin migraciones ni cambios de contrato. La portada («Mis clases de hoy») y el plan académico siguen
contando solo lo que ya empezó.
