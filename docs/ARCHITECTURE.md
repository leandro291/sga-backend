# ARCHITECTURE · sga-backend

Cómo está hecho el backend y por qué. Requisitos, reglas y flujos: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md). Instalación y comandos: [SETUP.md](SETUP.md).

## 1. Capas

Dependencias solo hacia abajo (equivalente al flujo unidireccional del front). Una capa solo importa de las de abajo:
`app.main | app.seed` → `app.api` → `app.modules` → `app.core`.
`(*)` marca lo previsto que aún no existe.

```
sga-backend/
├── pyproject.toml           # uv, Ruff, pyright, import-linter, entrypoint de fastapi
├── alembic.ini
├── migrations/              # plantilla async de Alembic; aquí se registran todos los modelos
├── docker-compose.yml       # PostgreSQL local
├── app/
│   ├── main.py              # crea la app (lifespan, CORS, routers)
│   ├── api/
│   │   ├── router.py        # junta los routers de los módulos bajo /api/v1
│   │   └── deps.py          # sesión de BD, usuario actual (*), permisos (*)
│   ├── core/                # configuración, base de datos, fecha (`hoy()`), Clerk (*), errores (*)
│   ├── modules/             # un paquete por dominio (sección 2)
│   └── seed/                # datos ficticios: `uv run python -m app.seed` (los usuarios de Clerk, en la 0.6)
└── tests/                   # replica la estructura de modules/; `conftest.py` fija la base `_test`
```

## 2. Módulos

Un módulo por dominio; nombres en español y `snake_case`.

| Módulo | Qué guarda |
|---|---|
| `auditoria` | registro de acciones sensibles: quién, cuándo, qué cambió |
| `estructura_academica` | organizaciones (universidad, facultades, escuelas, departamentos), carreras, sedes y aulas |
| `identidad` | personas, usuarios (enlace con Clerk), roles por organización y docentes |
| `planes_estudio` | planes versionados, cursos, prerrequisitos y equivalencias |
| `programacion` | periodos, calendario, secciones, grupos, horarios, temas por semana, sílabos y materiales |
| `matricula` | estudiantes, matrículas y su detalle por sección y grupo; valida y cambia de estado; calcula el horario del estudiante |
| `evaluacion` | unidades, evaluaciones, notas y actas; calcula el orden de mérito, el historial y el avance |
| `asistencia` | asistencia por sesión e inhabilitación |
| `constancias` | constancia de matrícula con QR (`documento`), reconocimiento sin QR y verificación pública |

La tabla va de abajo hacia arriba. El orden de dependencias es el de `layers` del segundo contrato de la sección 4,
de arriba hacia abajo: un módulo solo importa de los de abajo y los de una misma fila (`evaluacion | asistencia`)
no se importan entre sí. Tablas y columnas de cada módulo: [MODELO-DATOS.md](MODELO-DATOS.md).

Todos tienen la misma forma: `router.py` (endpoints: valida la entrada, llama al servicio y devuelve el schema;
**sin reglas de negocio**), `service.py` (reglas: cupos, prerrequisitos, cruces), `models.py` (tablas de
SQLAlchemy), `schemas.py` (modelos de Pydantic de la API, separados de las tablas) y `exceptions.py`.

`Deuda`, `Anuncio` y `Notificación` no tienen módulo: son estáticos por ahora (el porqué, en
[SYSTEM-DESIGN.md](SYSTEM-DESIGN.md)). Qué feature del front usa qué módulo: tabla en el
[ARCHITECTURE del front](https://github.com/leandro291/sga-frontend/blob/develop/docs/ARCHITECTURE.md).

## 3. Convenciones

- Entre módulos se llaman servicios, no se consultan tablas ajenas.
- Las claves foráneas y relaciones apuntan solo a módulos de abajo.
- El registro de todos los modelos (para la autogeneración de Alembic) va en `migrations/env.py`, fuera de `app`:
  `core` no puede importar de `modules`.
- Una sesión de BD por petición, entregada con `Depends` (alias `SesionBD`), sin compartirla entre tareas.
  `async_sessionmaker(..., expire_on_commit=False)` y relaciones con `selectinload`: en async no hay carga perezosa.
- «Hoy» se lee solo con `hoy()` (`app/core/fecha.py`): devuelve `FECHA_DEMO` si está fijada o, si no, la fecha
  de Lima. Nunca con `date.today()` ni `datetime.now()`, para que el seed y la API vean el mismo día.

## 4. import-linter

`pyproject.toml` tiene activos estos dos contratos. `app.main` y `app.seed` son la capa de arriba y no se importan
entre sí. Las FK van en texto (`"tabla.columna"`) y no son
imports: su dirección la revisa el reviewer contra [MODELO-DATOS.md](MODELO-DATOS.md) §3.

```toml
[[tool.importlinter.contracts]]
name = "Capas de la aplicación"
type = "layers"
layers = ["app.main | app.seed", "app.api", "app.modules", "app.core"]

[[tool.importlinter.contracts]]
name = "Dependencias entre módulos"
type = "layers"
containers = ["app.modules"]
layers = [
  "constancias", "evaluacion | asistencia", "matricula", "programacion", "planes_estudio",
  "identidad", "estructura_academica", "auditoria",
]
```

## 5. Decisiones y por qué

| Decisión | Motivo |
|---|---|
| PostgreSQL 18 | maneja las consultas de la matrícula (prerrequisitos, cruces, cupos, créditos); misma versión en Compose y CI, volumen en `/var/lib/postgresql` |
| FastAPI, no Rust con Axum | las reglas de matrícula se desarrollan más rápido en Python; el rendimiento extra de Rust no hace falta con unos 100 usuarios |
| uv, con Python 3.13 fijado | entorno, dependencias y comandos en una sola herramienta |
| SQLAlchemy 2 async + asyncpg | consistente con FastAPI async (convenciones de sesión en la sección 3) |
| Alembic con plantilla async | mismo motor que la app; toma la URL de `settings`, no de `alembic.ini` |
| pydantic-settings | configuración validada desde el entorno; `.env` fuera de git, solo `.env.example` |
| Ruff (`E F UP B SIM I ASYNC`) | lint y formato en una herramienta; `ASYNC` avisa de llamadas bloqueantes; excluye los `*.md` porque llevan ejemplos sin formatear |
| pyright `standard` | el modo por defecto; `strict` solo en los módulos que se elijan |
| pytest + httpx contra PostgreSQL real | cupos y restricciones se comportan distinto en un doble; la autenticación se reemplaza con `dependency_overrides` |
| `BackgroundTasks`, sin Celery | con esta escala basta; Celery o Redis solo si hace falta |
| XlsxWriter | exportar horario y notas a Excel |
| Seed con `random` y sin Faker | `random.Random(2026)` y listas fijas de nombres: Faker no trae `es_PE` y solo pondría nombres; vacía y recarga en una transacción (`TRUNCATE … RESTART IDENTITY`), así los `id` salen iguales en cada corrida |
| pytest sobre `sga_test` | el seed vacía toda la base; `tests/conftest.py` cambia `sga` por `sga_test` y se niega a correr si la base no termina en `_test` |
| `/salud` en `api/router.py`, no en un módulo | no es una regla de negocio |
| `/salud` responde `200` o `503` con el mismo cuerpo | sirve de health check y deja al front mostrar «API en línea, base de datos sin conexión» |
| `CORS_ORIGINS` es texto separado por comas | un campo de lista exigiría JSON en la variable |

## 6. Clerk (autenticación)

El backend solo verifica el token; no emite tokens ni guarda contraseñas.

- SDK `clerk-backend-api`: `authenticate_request_async` con `jwt_key` (verifica sin red) y `authorized_parties`
  (se contrasta con el claim `azp`). Confirmado con Context7 (SDK 7.1.0). El front envía `Authorization: Bearer`.
- El claim `external_id` identifica a la persona en nuestra BD; si falta (cuenta sin enlazar), `403`. Se añade en
  el panel de Clerk (Sessions → Customize session token) junto con `email`:
  `{"external_id": "{{user.external_id}}", "email": "{{user.primary_email_address}}"}`.
- Modo **Invite-only** (`restricted`): nadie se registra solo. Sin webhooks: la persona existe primero en nuestra
  BD y el backend crea su usuario en Clerk, con correo verificado (los correos son ficticios).
- Solo los usuarios de demostración (unos pocos por rol) tienen cuenta; el resto del seed son personas sin cuenta.
  La instancia de desarrollo limita esa creación a 100 peticiones cada 10 segundos.
- El dominio `@unac.edu.pe` lo valida el backend: la lista de permitidos de Clerk no aplica en Invite-only.
- Roles y permisos viven en nuestra BD, con una dependencia propia de FastAPI.
- Plan gratuito (Hobby): según el registro de cambios de Clerk (2026-02-05), 50 000 usuarios retenidos al mes.
  Reconfirmar en `clerk.com/pricing` antes de desplegar.

## 7. PDF y QR

WeasyPrint con plantillas Jinja2 en `modules/constancias/templates/`. El QR lo genera Segno como SVG
(`svg_inline`), se incrusta en el HTML y apunta a `/verificar/{código}`. `HTML(string=...).write_pdf()` es
bloqueante: se ejecuta fuera del bucle async. La imagen Docker necesita las librerías del sistema de WeasyPrint (Pango y otras).

El reconocimiento de mérito usa WeasyPrint igual que la constancia, pero sin QR.

## 8. Qué existe hoy y qué viene

**Hoy (esqueleto, fase 0):** `app/main.py` (lifespan que cierra el engine, CORS), `app/api/router.py`
(`GET /api/v1/salud`), `app/api/deps.py` (`SesionBD`), `app/core/config.py` (`Settings`: `database_url`,
`cors_origins`, `fecha_demo`), `app/core/fecha.py` (`LIMA` y `hoy()`) y `app/core/db.py` (engine, `session_factory` y `Base`, con convención de nombres e `int` →
`BIGINT`, `datetime` → `timestamptz`); los 9 módulos con sus modelos (`__init__.py` y `models.py`, sin
`relationship()`); `migrations/` con la migración inicial de las 31 tablas vigentes de
[MODELO-DATOS.md](MODELO-DATOS.md) y el plugin `alembic.ext.checkconstraint_byname`; `app/seed/` (`datos`, `estructura`,
`personas`, `programacion`, `matricula` y `evaluacion`: ver SETUP §7); `tests/conftest.py` (base `_test` y migración),
`tests/api/test_salud.py`, `tests/core/test_fecha.py`, `tests/seed/test_seed.py` y `tests/test_migracion.py`;
`docker-compose.yml`; `.github/workflows/ci.yml` (en cada PR: ruff, pyright,
lint-imports, la migración arriba, abajo y arriba más `alembic check`, y pytest con PostgreSQL de servicio). Dependencias: `fastapi[standard]`, `pydantic-settings`,
`sqlalchemy[asyncio]`, `asyncpg`, `alembic` y, de desarrollo, `pytest`, `httpx`, `ruff`, `pyright`, `import-linter`.

**Viene:** Clerk (`core`, `deps.py`, claves en `.env.example`; los usuarios de demostración y sus filas `usuario` y
`usuario_rol` son de la 0.6), el resto de cada módulo (`router.py`, `service.py`, `schemas.py`, `exceptions.py` y
`relationship()`) con su primer endpoint, la imagen Docker y las dependencias que aún no se instalan
(`clerk-backend-api`, `weasyprint`, `jinja2`, `segno`, `xlsxwriter`). El orden por fases está en [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 9. Pendiente

- Qué módulos pasan a pyright `strict`.
- Cupos concurrentes en la matrícula: evitar que dos estudiantes tomen el último cupo (transacciones o restricciones en la BD).
- Comprobar de punta a punta que `authenticate_request_async` acepta la petición de Starlette sin adaptador.
