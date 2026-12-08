# chore: aplica sugerencias del reviewer en material

- **Fecha:** 2026-12-08
- **PR:** [#18](https://github.com/leandro291/sga-backend/pull/18)
- **Spec:** 2026-12-08-sugerencias-material.md

## Qué cambió
- `subir_material`, para un archivo sin título (o solo espacios), responde `422` «Escribe un título.» (texto del
  lienzo); sin semana, `422` «Elige una semana.». Antes, un solo texto para los dos casos.
- `_prohibido()` de `app/api/deps.py` pasa a `prohibido()` y `router.py` la reutiliza para el `403` de material: el
  texto «No tienes permiso para entrar aquí.» vive en un solo lugar.
- Pruebas: parametrizado nuevo para título y semana faltantes; `test_subir_registra_auditoria` compara el `usuario_id`
  con el de Villanueva en vez de solo «no nulo».
- `SETUP.md` nombra las tres `CLOUDINARY_*` como opcionales; `ARCHITECTURE.md` §8 anota que el SDK lee el archivo
  entero en memoria (hasta 10 MB por subida).

## Por qué
Sugerencias menores del reviewer al aprobar 0.13 y el tope de 10 MB: un texto que no era del lienzo, el texto del `403`
repetido, una prueba que no comprobaba al usuario correcto y una frase ambigua.

## Riesgo
Ninguno: solo textos y pruebas; el contrato de la API no cambia.
