# feat: reconocimiento al mérito en PDF (9.3, backend)

- **Fecha:** 2026-12-11
- **PR:** https://github.com/leandro291/sga-backend/pull/39
- **Spec:** 2026-12-11-reconocimiento.md

## Qué cambió
- `GET /api/v1/estudiante/merito/{periodo}/reconocimiento` (solo estudiante; `periodo` = código): PDF A4 del reconocimiento
  al mérito, con `Content-Disposition: inline; filename="Reconocimiento_{periodo}.pdf"`. Solo el podio (`puesto ≤ 3`); periodo
  inexistente, en curso o fuera del podio responde un solo `404` «No figuras entre los tres primeros puestos de ese periodo.».
- `constancias.service.reconocimiento_pdf` usa `evaluacion.merito.merito_de` (9.2) y solo lee: sin QR, sin `documento`, sin
  auditoría y sin `commit`. N.º de registro derivado: `OM-{periodo}-{puesto:03d}-{código_estudiante}`; fecha = `hoy()`.
- Plantilla `reconocimiento.html` (diseño del lienzo, DejaVu Sans, una hoja); `base.html` suma el bloque `cabecera`, así que la
  constancia no cambia. Nuevos: `SinReconocimiento`, `pdf.renderizar` y `matricula.service.codigo_de`.
- Documentos: `SYSTEM-DESIGN.md` (§7 paso 4), `ARCHITECTURE.md` y `CLAUDE.md`.

## Por qué
Tarjeta 9.3 (RF-25 y RF-32, simplificado): quien queda entre los tres primeros puestos descarga su reconocimiento.

## Riesgo
Sin migraciones ni dependencias. Con empate puede haber más de tres alumnos en el podio (puesto compartido). El PDF sale en
DejaVu Sans, no en Atkinson como el lienzo.
