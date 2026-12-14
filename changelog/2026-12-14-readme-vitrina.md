# docs: README de presentación del backend

- **Fecha:** 2026-12-14
- **PR:** pendiente
- **Spec:** build normal

## Qué cambió
- `README.md` con portada: banner, insignias del stack, cifras clave, diagrama de arquitectura, reglas de negocio en tabla,
  rutas de la API en bloques desplegables por rol y tabla de documentación.
- `docs/banner.svg`: banner de cabecera con el logo y los colores de la app.
- `docs/arquitectura.jpg`: diagrama general del sistema, el mismo del frontend.
- Secciones «Lo que pasa detrás de cada pantalla» (recorrido del día y camino de una matrícula), «Documentos con QR verificable» y «Lo que mueve esta API».
- `docs/cifras.svg`, `docs/capas.svg`, `docs/stack.svg` y `docs/calidad.svg`: gráficos del README; diagramas del pago con Stripe y del despliegue.
- `docs/documentos.png`: constancia y reconocimiento generados con las plantillas reales y datos ficticios; `docs/capturas/`: tres pantallas del frontend (datos del seed).

## Por qué
El README era correcto pero se leía como una ficha técnica: no mostraba de entrada qué hace la API ni cómo encaja con el resto.

## Riesgo
Ninguno: solo documentación.
