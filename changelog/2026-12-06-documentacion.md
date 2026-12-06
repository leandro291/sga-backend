# docs: documentación del backend

- **Fecha:** 2026-12-06
- **PR:** https://github.com/leandro291/sga-backend/pull/4
- **Spec:** 2026-12-06-documentacion-back.md

## Qué cambió
- `docs/ARCHITECTURE.md`: capas, módulos, convenciones, import-linter, decisiones con su motivo, Clerk, PDF y QR.
- `docs/SYSTEM-DESIGN.md`: alcance, roles, RF-01 a RF-48, reglas de negocio, entidades, flujos y hoja de ruta.
- `docs/SETUP.md`: el árbol, las reglas y los contratos pasan a `ARCHITECTURE.md`; se enlazan los dos documentos.
- `changelog/` con esta entrada y la del esqueleto; `CLAUDE.md` enlaza los documentos nuevos.

## Por qué
Las decisiones y la arquitectura estaban en un Drive que ya no está accesible; ahora viven en el repo.

## Riesgo
Ninguno: solo documentación, sin cambios de código ni de configuración.
