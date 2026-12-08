# refactor: lee Cloudinary de tres variables en vez de CLOUDINARY_URL

- **Fecha:** 2026-12-08
- **PR:** https://github.com/leandro291/sga-backend/pull/16
- **Spec:** 2026-12-08-cloudinary-variables.md

## Qué cambió
- `Settings` deja `cloudinary_url` y suma `cloudinary_cloud_name`, `cloudinary_api_key` y `cloudinary_api_secret`
  (opcionales). `app/core/archivos.py` las pasa tal cual a `cloudinary.config(...)`; si falta alguna, `RuntimeError`
  que nombra las tres (la subida responde `500`). Sin `urlsplit`.
- `.env.example`, `CLAUDE.md`, `ARCHITECTURE.md`, `MODELO-DATOS.md` y `SETUP.md` nombran las tres variables.
- Pruebas: el fixture `falso` de `test_material.py` fija las tres; nuevo `tests/core/test_archivos.py`.

## Por qué
Así las muestra la consola de Cloudinary (Console › Settings › API Keys). Además, con esas tres en el `.env` la API
no arrancaba («Extra inputs are not permitted»), porque `Settings` no las conocía.

## Riesgo
**Hay que cambiar el `.env` local:** quien tenga `CLOUDINARY_URL=` no podrá arrancar la API («Extra inputs are not
permitted»). Arreglo: borrar esa línea y poner `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET`.
