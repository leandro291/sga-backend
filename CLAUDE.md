# CLAUDE.md

API del SGA (intranet académica): Python 3.13, FastAPI, SQLAlchemy async y PostgreSQL.

## Comandos

```bash
docker compose up -d && uv run alembic upgrade head   # PostgreSQL 18 y migraciones
uv run python -m app.seed                             # VACÍA la BD y la llena con datos ficticios (se niega con ENTORNO=produccion)
uv run python -m app.seed.produccion --inicio AAAA-MM-DD   # sin vaciar: 4 docentes, 7 cursos, 70 ficticios; `app.seed.reales <csv>` da de alta reales; `app.seed.primer_ciclo --inicio AAAA-MM-DD [--turnos N]` siembra el siguiente periodo (SETUP §7)
uv run python -m app.seed.clerk                       # cuentas de demo en Clerk; repetir tras cada app.seed
uv run python -m app.seed.cloudinary                  # sílabos de demo en Cloudinary; repetir tras cada app.seed
docker compose exec db createdb -U sga sga_test       # una vez: la base de pytest
uv run fastapi dev                                    # API en :8000 (docs en /docs)
uv run pytest tests/api/test_salud.py::test_salud_con_bd_caida_responde_503   # una sola prueba
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run lint-imports && uv run pytest
# el CI corre lo mismo, con `uv sync --locked` y su propia DATABASE_URL (`sga_test`)
```

## Arquitectura y no obvio
- `main | seed` → `api` → `modules` → `core` (módulo = `router`, `service`, `models`, `schemas`, `exceptions`; hoy `models`, más `service` en `estructura_academica`, `planes_estudio`, `identidad`, `auditoria`, `programacion`, `matricula` y `pagos` (estos tres con `schemas` y `exceptions`; `matricula.service.completar` es `POST /api/v1/matricula/completar` y `matricula.service.inicio_estudiante`, `GET /api/v1/estudiante/inicio`, `programacion.service.inicio_docente`, `GET /api/v1/docente/inicio` (`ClaseDeHoy` vive en `programacion`), `matricula.service.datos_constancia` con `constancias.service.constancia_pdf`, `GET /api/v1/matricula/{periodo}/constancia`, de cualquier periodo con matrícula completada) y `constancias`, que además tiene `pdf.py` y `templates/`): `docs/ARCHITECTURE.md`.
- import-linter: capas y módulos activos; `app.main` y `app.seed` no se importan entre sí (`docs/ARCHITECTURE.md` §4). Las FK en texto no las ve: van solo al mismo módulo o a uno de abajo.
- Seed de producción (`app.seed.produccion`, `app.seed.reales`, `app.seed.primer_ciclo`, `app.seed.clerk --docentes`, `app.seed.cloudinary --todas`): no vacía nada; `produccion` se niega si la base tiene personas o periodos y `primer_ciclo` solo añade el siguiente periodo; solo se prueba en una base aparte con `DATABASE_URL` por variable de entorno (`docs/SETUP.md` §7). El CSV de reales nunca va en git (`*.csv` ignorado).
- `GET /api/v1/salud` responde 200 o 503 con el mismo cuerpo.
- Auth: `requiere_rol(...)` (`app/api/deps.py`) en cada endpoint, salvo `GET /api/v1/verificar/{codigo}`, el único de negocio sin Clerk (público para el QR); el token se verifica sin red con `CLERK_JWT_KEY`. El rol de quien no tiene `external_id` sale del claim `rol` (metadata pública de Clerk) y solo `GET /api/v1/yo` crea su registro en el primer ingreso, y al estudiante lo crea con la deuda del derecho de matrícula e ingreso en el periodo según la fecha (`programacion.periodo_de_ingreso`: el en curso y, en vacaciones, el siguiente) (`app/api/primer_ingreso.py`, `docs/ARCHITECTURE.md` §6). En pruebas, `app.dependency_overrides[claims_del_token]` y la fixture `sesion_demo` (`docs/ARCHITECTURE.md` §6).
- `pytest` usa `sga_test` (la base de `DATABASE_URL` con `_test`), la migra sola y se niega a correr si el engine no apunta a una base `_test`; si el 5432 está ocupado, cambia el puerto publicado y la URL en `.env`.
- Deudas y pagos (`app/api/pagos.py`, módulo `pagos`, entre `matricula` y `programacion`): debe quien tiene una deuda sin un `pago` `succeeded` (`pagos.service.tiene_deuda`, no se guarda). Stripe solo en modo prueba y solo por `app/core/pasarela.py`: sin las dos claves de prueba, «Pagar» y el webhook dan `503`; en pruebas no hay red (fixture `claves_falsas`, y `tests/conftest.py` borra las claves del `.env`). El pago lo escribe únicamente el webhook firmado.
- Cloudinary (`app/core/archivos.py`): el SDK es síncrono, cada llamada va con `asyncio.to_thread`; archivos privados (`raw`, `authenticated`) con URL firmada. En pruebas no hay red: fixture `falso` (`tests/conftest.py`: `monkeypatch` sobre `cloudinary.uploader.upload` y `destroy` y los tres `settings.cloudinary_*`). El sílabo del docente se reemplaza (no hay `409`); `GET /api/v1/docente/material` lo arma `evaluacion/service.py` (`programacion` no puede importar `evaluacion`).
- «Hoy» se lee solo con `hoy()` (`app/core/fecha.py`): `FECHA_DEMO` o la fecha de Lima. El seed exige que caiga en 2026B; pytest la fija en 2026-12-03.
- `GET /api/v1/docente/secciones` y `GET /api/v1/secciones/{id}/alumnos` viven en `app/api/docente.py`: `evaluacion` calcula las notas y `asistencia` las faltas; no se importan entre sí (misma fila de capas), así que el router los une por `detalle_id`. Una sección ajena o inexistente da `403`.
- `GET` y `PUT /api/v1/secciones/{id}/notas` y `GET .../notas/excel` viven en `app/api/docente.py` y `evaluacion/notas.py`: solo se edita la unidad vigente por calendario (`formula.unidad_vigente`, regla 11) mientras no esté publicada, un guardado es todo o nada con una sola entrada de auditoría, y `nota` vacía borra la fila. Solo la unidad vigente se publica (`POST …/unidades/{n}/publicar`, `evaluacion/publicacion.py`; publicar no cambia cuál es la vigente); el acta (`evaluacion/actas.py`) se crea perezosa al arrancar la API y al leer notas, no hay planificador.
- `GET /api/v1/secciones/{id}/sesiones` y `GET` y `PUT …/sesiones/{horario_id}/{semana}` viven en `app/api/docente.py` y `asistencia/sesiones.py` (una sesión = `(horario, semana)`; `asistencia` importa `matricula` y `programacion`): el `PUT` trae una marca por alumno de la sesión, es todo o nada y solo vale en sesiones ya empezadas del periodo en curso; `inhabilitado` es `faltas × 10 ≥ programadas × 3` (`asistencia.service.esta_inhabilitado`). Sin auditoría.
- `GET /api/v1/estudiante/merito` lo arma `evaluacion/merito.py` y solo lee: el puesto se calcula al pedirlo (promedio ponderado por créditos, mismo periodo y ciclo, solo con la U4 vencida). `merito_de(session, persona_id, periodo_id)` lo usa `constancias.service.reconocimiento_pdf`, `GET /api/v1/estudiante/merito/{periodo}/reconocimiento` (PDF A4 solo del podio, `puesto ≤ 3`; un solo `404` fuera; sin QR, sin `documento`, sin auditoría). Los promedios por lote salen de `evaluacion.service.promedios_finales`, el mismo cálculo de las notas del docente.
- `GET /api/v1/estudiante/plan-academico` lo arma `evaluacion/avance.py` y solo lee (sin `commit` ni actas): aprobado = nota final ≥ 11 (`NOTA_APROBATORIA`) en un periodo con la U4 vencida (`merito.publicado`); cursando = periodo ya empezado y sin publicar; habilitado = todos sus prerrequisitos aprobados. `promedio_ponderado` es el acumulado de `/estudiante/merito` (`merito.ponderado`). Los detalles de matrícula los da `matricula.service.detalles_matriculados`.
- `GET /api/v1/estudiante/asistencia` lo arma `asistencia/estudiante.py` y solo lee: para el periodo en curso, cada curso del alumno con sus totales A/T/F/J, su % e inhabilitado (de `asistencia_de_seccion`, sin repetir la regla 8) y su marca en cada clase de los bloques de su sección y de **su grupo**; `ahora` se calcula con `ahora()` y `semana_actual` con `hoy()`.
- `GET`, `PUT` y `POST /completar` de `/api/v1/matricula` piden `evaluacion.avance.acceso_a_matricula` y pasan su `Acceso` a `matricula.service` (`matricula` no importa `evaluacion`): aprobado = nota final ≥ 11 publicada; mientras su matrícula en curso no se publica (U4 sin vencer) está congelada: `GET` la devuelve con `habilita_desde` y `PUT`/`POST` dan `409`. Para ver o armar 2027A en la demo, `FECHA_DEMO=2026-12-19`.
- Lo que ve el estudiante (cursos, horario, material, asistencia, calificaciones) sale de `matricula.service.periodo_visible`: el periodo en curso y, sin matrícula completada en él, el próximo ya matriculado (que sale con `estado` `en_curso` aunque no haya empezado).
- Ruff excluye los `*.md`. `.env` está ignorado; solo se versiona `.env.example`.
- `GET /api/v1/estudiante/calificaciones` lo arma `evaluacion/calificaciones.py` y solo lee (sin `commit` ni `cerrar_actas_vencidas`: el acta se deriva del calendario): reutiliza `evaluacion.service.notas_de_detalles` y `matricula.service.detalles_matriculados`, pero la `nota` de una unidad solo sale si está publicada (la del docente en la unidad vigente no se ve) y el `promedio`, solo con ninguna unidad con evaluaciones `pendiente`.

## Documentos

- `docs/SETUP.md`: instalar y configurar por primera vez.
- `docs/ARCHITECTURE.md`: antes de crear o tocar módulos, capas, import-linter, Clerk, PDF y QR, y Cloudinary.
- `docs/SYSTEM-DESIGN.md`: requisitos (RF-xx), reglas de negocio, entidades y flujos.
- `changelog/`: una entrada por PR; copia el formato de las entradas existentes en `changelog/`.
- Reglas comunes de ambos repos: `CLAUDE.md` de la carpeta contenedora `Proyecto-SGA/` (solo local; Claude Code lo carga solo).
