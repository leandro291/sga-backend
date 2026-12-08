# feat: sube el sílabo y el material a Cloudinary

- **Fecha:** 2026-12-08
- **PR:** https://github.com/leandro291/sga-backend/pull/14
- **Spec:** 2026-12-08-cloudinary.md (tarjeta 0.13)

## Qué cambió
- Dependencia: `cloudinary` 1.47.0 (síncrono: cada llamada con `asyncio.to_thread`).
- `Settings` y `.env.example`: `CLOUDINARY_URL` (opcional; vacía en el ejemplo).
- `app/core/archivos.py`: `subir`, `borrar` y `url_firmada`. Archivos privados (`resource_type="raw"`,
  `type="authenticated"`) con URL firmada sin vencimiento; las credenciales salen de `CLOUDINARY_URL` en cada uso.
- `POST /api/v1/secciones/{seccion_id}/material` (`multipart/form-data`): el docente sube el sílabo (solo PDF, sin
  semana, título «Sílabo») o un archivo de una semana (PDF, PPTX, DOCX, XLSX o ZIP). Valida extensión, firma del
  contenido, vacío y 50 MB; busca duplicados antes de subir; guarda solo los metadatos en `material` con su auditoría.
  `401`, `403` (sección inexistente o ajena), `409`, `422`, `502`. Si la BD falla tras subir, borra el archivo.
- `programacion`: `service.subir_material`, `schemas.MaterialSubido` y `exceptions.py`. `identidad.service.usuario_id_de`
  para la auditoría.
- Pruebas (`tests/api/test_material.py`, 11): metadatos guardados, auditoría, sílabo único, validación, permisos, falla
  de Cloudinary y de la BD. Sin red: `monkeypatch` sobre `cloudinary.uploader.upload` y `destroy`.
- Documentos: `ARCHITECTURE.md` (§1, §8 nueva «Archivos (Cloudinary)», §9 y §10 renumeradas), `SETUP.md` (§3, §6),
  `MODELO-DATOS.md` (§8) y `CLAUDE.md`.

## Por qué
Base para que el docente suba el sílabo y el material de su clase (RF-37, RF-38; tarjeta 7.2).

## Riesgo
Sin «Allow delivery of PDF and ZIP files» activo en Cloudinary, la descarga de PDF y ZIP falla (la subida funciona).
No se confirmó el tope por archivo del plan gratuito en `raw`: si es menor de 50 MB, Cloudinary rechaza archivos que
aceptamos (`502`). La URL firmada no vence: quien la recibe puede compartirla. Si la BD falla y también el borrado,
queda un archivo huérfano (su `public_id` va al log). El archivo pasa por el backend sin límite previo de tamaño: uno
enorme se rechaza recién al validar.
