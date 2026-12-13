# docs: explica el formato de CLOUDINARY_URL en .env.example

- **Fecha:** 2026-12-08
- **PR:** https://github.com/leandro291/sga-backend/pull/15
- **Spec:** build normal

## Qué cambió
- `.env.example`: comentario encima de `CLOUDINARY_URL` con el formato
  `cloudinary://<api_key>:<api_secret>@<cloud_name>` y dónde copiarla (Console › Settings › API Keys).
  La variable sigue vacía.

## Por qué
Quien copia `.env.example` a `.env` no sabía qué forma tiene la URL ni de dónde sacarla.

## Riesgo
Ninguno: `Settings` ignora la línea de comentario y `cloudinary_url` queda en `None`.
