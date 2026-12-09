# feat: constancia de matrícula en PDF con QR (backend)

- **Fecha:** 2026-12-09
- **PR:** pendiente
- **Spec:** 2026-12-09-constancia-matricula.md

## Qué cambió
- `GET /api/v1/estudiante/constancia` (solo estudiante): PDF A4 de la matrícula `completado` del periodo en curso, con
  titular, código de estudiante, plan, sede, periodo, N.º de matrícula, fecha de emisión (hora de Lima), cursos con
  créditos, sección, grupo y horario (sin aula), total de créditos, QR a `/verificar/{código}` y el código en texto.
  `Content-Disposition: inline; filename="Constancia_Matricula_{periodo}_{número}.pdf"`. Sin periodo en curso, sin
  matrícula o en borrador: `404`.
- `matricula.service.datos_constancia` (con `CursoConstancia`, `DatosConstancia` y `SinMatriculaCompletada`) y
  `constancias.service.constancia_pdf`; plantilla `constancias/templates/constancia.html`, que extiende `base.html`.
- `emitir_documento` ahora recibe `usuario_id`, devuelve la fila `Documento` y registra en auditoría (`crear`, tabla
  `documento`) solo la primera vez (`INSERT … ON CONFLICT DO NOTHING RETURNING`).
- Fuente del PDF: DejaVu Sans (`base.html`).
- Pruebas: datos de Alejandra (5 cursos, total y bloques ordenados), borrador, sin periodo en curso y sin matrícula, una
  sola auditoría al emitir dos veces, PDF `%PDF-`, endpoint (`200`, `404`, `403`, `401`, `/docs`). Las fixtures
  `en_borrador`, `cuentas` y `documentos_limpios` pasan a `tests/conftest.py`.
- `SYSTEM-DESIGN.md` §7, `ARCHITECTURE.md` §1, §7 y §9, y `CLAUDE.md`.

## Por qué
Tarjeta 3.3 (RF-19 y RF-32): el estudiante con la matrícula del periodo en curso completada imprime una constancia
verificable, con la auditoría de su emisión pendiente de la 0.11 (RF-04).

## Riesgo
Un `GET` que escribe: la primera vez crea el `documento` y su auditoría; es idempotente (si se prefiere semántica
estricta, pasa a `POST`). El QR apunta a `/verificar/{código}` del front, que llega con la 3.4: hasta entonces el
enlace da `404` en el front, aunque el código ya es válido en `GET /api/v1/verificar/{código}`. La fuente depende de
la máquina: DejaVu en Docker y CI, la sans-serif del sistema si falta.
