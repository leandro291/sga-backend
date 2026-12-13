# feat: el estudiante nuevo nace con la deuda de matrícula y, al pagarla, matricula el primer ciclo

- **Fecha:** 2026-12-13
- **PR:** https://github.com/leandro291/sga-backend/pull/55
- **Spec:** 2026-12-13-alta-con-deuda-matricula.md

## Qué cambió
- `GET /api/v1/yo` crea al estudiante nuevo con su deuda del «Derecho de matrícula» en la misma transacción (un solo
  `commit`): monto y moneda del concepto (120, `pen`), nunca de un claim; código `{código}-{AA}{A|B}-0001`, emitida
  hoy y vence `max(plazo_fin, hoy)` (la base exige `vence_el >= emitida_el`). Con deuda arma el borrador pero no completa
  la matrícula (regla 3); al pagar (webhook) se libera. Sin endpoints ni migraciones nuevos.
- **Cambia la decisión 7 de `rol-en-clerk`:** el periodo de ingreso del estudiante nuevo pasa de «el periodo en curso» a
  «el periodo de matrícula» (`programacion.periodo_de_matricula`, hoy 2027A) y el código, a su año (`27…`): así su primer
  ciclo es el 1 (con ingreso 2026B saldría el 2).
- Sin periodo de matrícula, o sin el concepto de matrícula, el alta del estudiante da `503` («No hay una matrícula
  abierta. Inténtalo más tarde.»), con rollback y nada creado. El docente no cambia.
- `pagos.service.emitir_derecho_de_matricula` (no repite; `flush` sin `commit`) y `SinConceptoDeMatricula`;
  `matricula.service.crear_estudiante` recibe el `PeriodoMatricula`. `app.seed.reales` usa la misma función (mismo
  código, monto y vencimiento a 30 días que antes).
- Nuevo `uv run python -m app.seed.primer_ciclo --inicio AAAA-MM-DD [--turnos N]`: crea el periodo con su calendario y,
  por turno, las 7 secciones de ciclo 1 (22 plazas cada una) sin vaciar nada; repetirlo no cambia nada. Se extrajo
  `produccion.armar_secciones`. Se niega sin escribir si `--inicio` no es posterior a hoy o si los turnos no caben
  (8 como máximo con el seed de producción); si el periodo ya tenía secciones, esquiva sus docentes y aulas.
- `emitir_derecho_de_matricula` solo reutiliza una deuda de la misma persona: un código de pago ocupado por otra
  persona hace fallar el `unique` (el alta da `403`) en vez de dejar al estudiante sin deuda. La descripción OpenAPI
  del `503` de `GET /yo` ahora dice sin periodo de matrícula, sin concepto o sin códigos libres; el `503` sin
  concepto se registra en el log (el texto al usuario no cambia).
- Documentos: `SETUP.md` (comando, «Dar de alta», «Borrar a un invitado», pasos del director), `ARCHITECTURE.md` §6,
  `SYSTEM-DESIGN.md` §7 y `CLAUDE.md`.

## Por qué
Quien entra por primera vez debe poder matricular el primer ciclo después de pagar el derecho de matrícula (RF-16, RF-35).

## Riesgo
Toca dinero y acceso. Cubierto sin red: monto desde la base (un claim `monto` se ignora), una deuda por estudiante aunque
entre dos veces o a la vez, `503` sin periodo o sin concepto sin filas nuevas, `409` sin cupo, y el recorrido alta →
borrador → «deuda pendiente» → aviso de pago firmado con secreto falso → matrícula completada. Las cuentas ya creadas
(ingreso 2026B, sin deuda) no se regularizan: se borran con el SQL de SETUP y reingresan. Hay que correr
`app.seed.primer_ciclo` en Neon (SETUP §7) antes de que entre el primer estudiante, y repetirlo para 2027B antes del
29-03-2027: desde esa fecha no hay «siguiente» y el alta da `503`. Los borradores abandonados ocupan plaza.
