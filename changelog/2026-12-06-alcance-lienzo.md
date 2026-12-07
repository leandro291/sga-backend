# docs: ajusta el alcance al lienzo

- **Fecha:** 2026-12-06
- **PR:** https://github.com/leandro291/sga-backend/pull/6
- **Spec:** 2026-12-06-alcance-lienzo.md

## Qué cambió
- `docs/SYSTEM-DESIGN.md`: el MVP es el del lienzo (solo estudiante y docente). Lo administrativo (panel, roles de
  coordinación, secretaría y administración, trámites, reportes, rectificación y retiro, matrícula extemporánea,
  corrección de notas tras el cierre y cambio de rol) pasa a «Fuera del MVP (futuro)», con su descripción y sin reutilizar
  números de RF. RF-13, RF-20, RF-23, RF-32 y RF-47 quedan «Simplificado»; RF-06 a RF-12 son datos del seed. Regla 9 nueva
  (estudiante o docente, nunca ambos), reglas 5 a 7 ajustadas, flujos sin trámites y hoja de ruta con las listas del
  tablero SGA-PW. §5 sin `TipoTrámite` ni `Trámite`.
- `docs/MODELO-DATOS.md`: se quitan `tipo_tramite` y `tramite`; `documento` usa `matricula_id` como PK y FK (1:0..1).
  `matricula.tipo` y `detalle_matricula.estado` quedan como fase futura. Quedan 31 tablas vigentes y 3 de fase futura.
  `rol` y `usuario_rol` no cambian; «Lo valida el servicio» suma la regla 9.
- `docs/ARCHITECTURE.md` y `docs/SETUP.md`: salen los módulos `tramites` y `reportes`; `constancias` suma el
  reconocimiento sin QR; el orden de capas de §4 sigue a MODELO-DATOS; XlsxWriter exporta horario y notas.

## Por qué
El director redujo el MVP al lienzo «SGA · Rediseño visual»: lo administrativo no entra, pero queda documentado como
futuro para escalar. La tarjeta 0.4 (modelos y migraciones) depende de esto.

## Riesgo
Ninguno: solo documentación.
