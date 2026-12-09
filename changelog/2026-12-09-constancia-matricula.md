# feat: constancia de matrícula en PDF con QR (backend)

- **Fecha:** 2026-12-09
- **PR:** https://github.com/leandro291/sga-backend/pull/23
- **Spec:** 2026-12-09-constancia-matricula.md

## Qué cambió
- `GET /api/v1/matricula/{periodo}/constancia` (solo estudiante; `periodo` = código, p. ej. `2027A`): PDF A4 de la
  matrícula `completado` de ese periodo (pasado, en curso o futuro), con titular, código de estudiante, plan, sede,
  periodo, N.º de matrícula, fecha de emisión (hora de Lima), cursos con créditos, sección, grupo y horario (sin aula),
  total de créditos, QR a `/verificar/{código}` y el código en texto.
  `Content-Disposition: inline; filename="Constancia_Matricula_{periodo}_{número}.pdf"`. Periodo inexistente, sin
  matrícula o en borrador: `404` «No tienes una matrícula completada en ese periodo.». Cada periodo tiene su
  `documento` (código y auditoría `crear`).
- Revisión del director (9 dic): la ruta anterior, bajo `/estudiante`, se borra (no estaba publicada) y la reemplaza la de
  `/matricula/{periodo}/constancia`. Nuevo `programacion.service.periodo_por_codigo`; `datos_constancia` y
  `constancia_pdf` reciben el periodo; el código no se valida de forma aparte (si no coincide, `404`).
- `matricula.service.datos_constancia` (con `CursoConstancia`, `DatosConstancia` y `SinMatriculaCompletada`) y
  `constancias.service.constancia_pdf`; plantilla `constancias/templates/constancia.html`, que extiende `base.html`.
- `emitir_documento` ahora recibe `usuario_id`, devuelve la fila `Documento` y registra en auditoría (`crear`, tabla
  `documento`) solo la primera vez (`INSERT … ON CONFLICT DO NOTHING RETURNING`).
- Fuente del PDF: DejaVu Sans (`base.html`).
- Pruebas: datos de Alejandra (2026B con 5 cursos, total y bloques ordenados; 2027A completada), borrador, periodo
  inexistente (`2099Z`) y sin matrícula, un `documento` y una auditoría por periodo y una sola al repetir, PDF `%PDF-`,
  endpoint (`200` para 2026B y 2027A, `404`, `403`, `401`, la ruta vieja da `404`, `/docs`). Las fixtures `en_borrador`,
  `completada_2027a_alejandra`, `cuentas` y `documentos_limpios` están en `tests/conftest.py`.
- `SYSTEM-DESIGN.md` §7, `ARCHITECTURE.md` §1, §7 y §9, y `CLAUDE.md`.

## Por qué
Tarjeta 3.3 (RF-19 y RF-32): el estudiante con una matrícula completada, de cualquier periodo, imprime una constancia
verificable (en `/matricula` y en la portada), con la auditoría de su emisión de la 0.11 (RF-04).

## Riesgo
Un `GET` que escribe: la primera vez crea el `documento` y su auditoría; es idempotente (si se prefiere semántica
estricta, pasa a `POST`). El QR apunta a `/verificar/{código}` del front, que llega con la 3.4: hasta entonces el
enlace da `404` en el front, aunque el código ya es válido en `GET /api/v1/verificar/{código}`. La fuente depende de
la máquina: DejaVu en Docker y CI, la sans-serif del sistema si falta.
