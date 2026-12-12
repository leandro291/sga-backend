# feat: orden de mérito del estudiante (9.2, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/38
- **Spec:** 2026-12-11-orden-merito.md

## Qué cambió
- `GET /api/v1/estudiante/merito` (solo estudiante): sus periodos ya empezados, del más nuevo al más viejo, con su puesto, el
  total del grupo, el promedio ponderado por créditos, el ciclo y si hay empate (`null` mientras el periodo está en curso),
  más el promedio ponderado acumulado. Se calcula al pedirlo y no se guarda.
- Código nuevo en `evaluacion/merito.py`: `puestos`, `merito_de` (contrato de la 9.3) y `orden_de_merito`. Un periodo se
  publica al vencer la fecha límite de su U4 (regla 11); el grupo es el mismo periodo y ciclo; mismo promedio a 2 decimales =
  mismo puesto y el siguiente salta.
- `evaluacion.service.promedios_finales` (promedio final por lote) sale de `alumnos_con_notas`, que lo sigue usando sin cambiar
  lo que devuelve. Piezas de apoyo: `matricula.periodos_del_estudiante`, `matricula.cursadas_del_ciclo` y
  `planes_estudio.creditos_de_cursos`.
- Seed: Alejandra queda 2.º en 2026A, 3.º en 2025A, 19.º en 2025B y 15.º en 2024B (de 44), ajustando solo las notas de los
  demás alumnos de su cohorte en esos periodos.
- Documentos: `SYSTEM-DESIGN.md` (flujo del orden de mérito), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 9.2 (RF-25): el estudiante ve su puesto y promedio ponderado por periodo. La 9.3 (reconocimiento en PDF) reutiliza
`merito_de`.

## Riesgo
Sin migraciones ni dependencias. La refactorización de `alumnos_con_notas` está protegida por sus pruebas. El seed cambia las
notas de los alumnos de la cohorte 2024B en 2024B, 2025A, 2025B y 2026A: hay que volver a correr `python -m app.seed`.
Unas 10 consultas por periodo y hasta 6 periodos por petición; con 90 alumnos basta.
