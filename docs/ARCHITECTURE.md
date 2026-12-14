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
├── render.yaml              # Blueprint de Render: la API en línea (SETUP §10)
├── Dockerfile               # imagen de la API con las librerías del sistema de WeasyPrint (sección 7)
├── app/
│   ├── main.py              # crea la app (lifespan, CORS, routers)
│   ├── api/
│   │   ├── router.py        # junta los routers de los módulos bajo /api/v1; `/salud`, `/yo`, `/verificar`, `/docente/inicio`, `/docente/material`, subir, agregar enlaces, renombrar y quitar material, `/matricula`, `/matricula/{periodo}/constancia`, `/estudiante/inicio`, `/estudiante/deuda`, `/estudiante/cursos`, `/estudiante/merito`, `/estudiante/merito/{periodo}/reconocimiento`, `/estudiante/plan-academico`, `/estudiante/planes/{plan_id}`, `/estudiante/material`, `/estudiante/asistencia`, `/estudiante/horario/excel`, `/estudiante/calificaciones`; incluye los routers de `docente.py` y `pagos.py`
│   │   ├── docente.py       # `/docente/secciones`, `/secciones/{id}/alumnos` (une notas y faltas por `detalle_id`, sección 3) `/secciones/{id}/formula` y `/secciones/{id}/notas` (con su `/excel`) y `/secciones/{id}/unidades/{n}/publicar`
│   │   ├── pagos.py         # `/estudiante/deuda`, `/estudiante/deudas/{id}/pagar` y `/pagos/webhook` (sin sesión, con firma)
│   │   └── deps.py          # sesión de BD, usuario actual y permisos por rol (`requiere_rol`)
│   ├── core/                # configuración, base de datos, fecha (`hoy()`, `ahora()`), Clerk (`clerk.py`), Excel (`excel.py`), Cloudinary (`archivos.py`), Stripe (`pasarela.py`), errores (*)
│   ├── modules/             # un paquete por dominio (sección 2)
│   │   └── constancias/     # `pdf.py` (`qr_svg`, `renderizar`, `generar_pdf`), `service.py`, `exceptions.py` y `templates/` (`base.html`, `constancia.html`, `reconocimiento.html`)
│   └── seed/                # datos ficticios: `python -m app.seed`; cuentas de demo en Clerk: `python -m app.seed.clerk`; sílabos de demo: `python -m app.seed.cloudinary`; seed sin vaciar: `python -m app.seed.produccion`, `python -m app.seed.reales` y `python -m app.seed.primer_ciclo` (SETUP §7)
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
| `pagos` | conceptos de pago, deudas y pagos; dice si una persona debe (`tiene_deuda`, que usa `matricula`), arma su estado de cuenta, abre la página de pago de Stripe y registra el pago que avisa el webhook |
| `matricula` | estudiantes, matrículas y su detalle por sección y grupo; valida y cambia de estado; calcula el horario del estudiante y la nómina de una sección; da la ficha del estudiante (`ficha_del_estudiante`: código, plan, periodo de ingreso y sede) y el detalle de sus cursos matriculados por periodo (`detalles_matriculados`); define `Acceso` (cursos aprobados y si su matrícula está `Congelada`) que le pasa el router |
| `evaluacion` | unidades, evaluaciones, notas y actas; calcula el historial y el avance, y las notas y el promedio de los alumnos de una sección; lee y guarda la fórmula de calificación (`formula.py`); registra las notas por evaluación y las exporta a Excel (`notas.py`); publica la unidad vigente por calendario (`publicacion.py`; publicar no cambia cuál es la vigente) y cierra las actas vencidas de forma perezosa (`actas.py`); calcula el orden de mérito al pedirlo, sin guardarlo (`merito.py`: `merito_de`, que usa `constancias.reconocimiento_pdf`, `orden_de_merito`, y `publicado` y `ponderado`, que reutiliza `avance.py`); calcula el plan académico del alumno al pedirlo, sin guardarlo (`avance.py`: `plan_academico`, estado de cada curso, resumen, ciclos y equivalencias; `NOTA_APROBATORIA` = 11); arma las calificaciones publicadas del alumno con solo lectura (`calificaciones.py`: `calificaciones_del_estudiante`, que reutiliza `service.notas_de_detalles` y enmascara lo no publicado) |
| `asistencia` | asistencia por sesión e inhabilitación; calcula las faltas, el % de asistencia y la inhabilitación (30 %) de una sección (`service.py`); lista las sesiones de una sección, trae la lista de alumnos de una y guarda sus marcas (`sesiones.py`); arma lo que ve el alumno en sus cursos (`estudiante.py`) |
| `constancias` | constancia de matrícula con QR (`documento`), reconocimiento al mérito sin QR (`reconocimiento_pdf`, solo el podio) y verificación pública |

La tabla va de abajo hacia arriba. El orden de dependencias es el de `layers` del segundo contrato de la sección 4,
de arriba hacia abajo: un módulo solo importa de los de abajo y los de una misma fila (`evaluacion | asistencia`)
no se importan entre sí. Tablas y columnas de cada módulo: [MODELO-DATOS.md](MODELO-DATOS.md).

Todos tienen la misma forma: `router.py` (endpoints: valida la entrada, llama al servicio y devuelve el schema;
**sin reglas de negocio**), `service.py` (reglas: cupos, prerrequisitos, cruces), `models.py` (tablas de
SQLAlchemy), `schemas.py` (modelos de Pydantic de la API, separados de las tablas) y `exceptions.py`.

`Anuncio` y `Notificación` no tienen módulo: son estáticos por ahora (el porqué, en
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
- Los módulos de una misma fila de capas (`evaluacion | asistencia`) no se importan. Si una pantalla necesita datos de
  los dos, cada módulo calcula lo suyo y el router los une por id, solo copiando campos, sin reglas: así lo hace
  `GET /api/v1/secciones/{seccion_id}/alumnos` en `app/api/docente.py`, que une la nota (`evaluacion`) y las faltas
  (`asistencia`) de cada alumno por `detalle_id`. Los routers de varios endpoints de un mismo rol van en su propio
  archivo de `app/api/` (`docente.py`), incluido en `router.py`.
- Lo mismo con las notas y la matrícula: `matricula` no puede importar `evaluacion`, así que el router de `/matricula`
  (`GET`, `PUT` y `POST /completar`) pide `evaluacion.avance.acceso_a_matricula` (aprobados con nota ≥ 11 publicada y
  matrícula congelada) y pasa ese `Acceso` a `matricula.service`, que lo exige en `ver_matricula`, `guardar_borrador` y
  `completar`. Congelada, el `PUT` y el `POST` responden `409`.
- Toda acción sensible llama a `auditoria.service.registrar` con la misma sesión, antes del commit: el cambio y
  su entrada se guardan juntos o ninguno. Formato de `cambios` en [MODELO-DATOS.md](MODELO-DATOS.md) §5.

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
  "constancias", "evaluacion | asistencia", "matricula", "pagos", "programacion", "planes_estudio",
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
| openpyxl 3.1.5 (`core/excel.py`, `generar_xlsx`) | exportar horario y notas a Excel con una sola dependencia (escribe el `.xlsx` y la prueba lo abre con la misma librería; Python puro, sin tocar `Dockerfile` ni CI). Todo texto se guarda como texto (`data_type = "s"`), así un valor que empieza con `=` no se vuelve fórmula. Síncrona: decenas de filas tardan milisegundos |
| Seed con `random` y sin Faker | `random.Random(2026)` y listas fijas de nombres: Faker no trae `es_PE` y solo pondría nombres; vacía y recarga en una transacción (`TRUNCATE … RESTART IDENTITY`), así los `id` salen iguales en cada corrida |
| pytest sobre `sga_test` | el seed vacía toda la base; `tests/conftest.py` cambia `sga` por `sga_test` y se niega a correr si la base no termina en `_test` |
| Stripe Checkout solo con tarjeta: `allowed_payment_method_types=["card"]` | la tarjeta confirma al instante, así basta un evento. La versión de API del SDK `stripe` 17.1.0 ya no acepta `payment_method_types` al crear la sesión |
| `core/pasarela.py` es lo único que habla con Stripe (`create_async`, sobre httpx) | como `core/clerk.py`: las pruebas lo sustituyen y no salen a la red. Sin las dos claves, o con una que no sea de prueba, `disponible()` es falso |
| El pago se guarda solo con el webhook; fila de la deuda bloqueada (`FOR UPDATE`) e id de PaymentIntent único | Stripe puede repetir un aviso: no hace falta tabla de eventos |
| `/salud` en `api/router.py`, no en un módulo | no es una regla de negocio |
| `/salud` responde `200` o `503` con el mismo cuerpo | sirve de health check y deja al front mostrar «API en línea, base de datos sin conexión» |
| `CORS_ORIGINS` es texto separado por comas | un campo de lista exigiría JSON en la variable |
| Demo en línea: front en Vercel, API en Render (plan gratuito) y base en Neon (SETUP §10) | gratis y sin dominio propio. Se acepta ~1 min de espera tras inactividad; Stripe en modo prueba y el Clerk de desarrollo que ya usa local (producción pide DNS y credenciales de Google propias) |
| Base y API en Virginia (`aws-us-east-1` y región `virginia`) | juntas: las consultas no cruzan el continente |
| Nombres `sga-intranet` (Vercel) y `sga-api` (Render) | sin «unac», para no parecer el sitio oficial |
| Se publica con datos limpios: seed de producción más los estudiantes reales invitados | decisión del director; la regla de datos está en SYSTEM-DESIGN §1 |
| `alembic upgrade head` en el `CMD` del contenedor | el `preDeployCommand` de Render es solo de pago y el gratuito no tiene shell. Una sola instancia: sin carreras. Si falla, queda la versión anterior |
| Sin tocar el puerto | `fastapi run` ya lee `PORT` (Render usa 10000); sin la variable sigue en 8000 |
| `render.yaml` (Blueprint) en este repo | deja escrita la configuración |
| `autoDeployTrigger: commit`, no `checksPass` | el CI corre solo en `pull_request`: el commit de merge en `main` no tiene checks y Render no desplegaría |
| Vercel despliega solo `main` | `CORS_ORIGINS` y `CLERK_AUTHORIZED_PARTIES` son listas exactas; cada preview tiene otra URL |
| Versión de Node y pnpm en el panel de Vercel | Node 24.x y `ENABLE_EXPERIMENTAL_COREPACK=1` para el pnpm de `packageManager`; sin cambiar `package.json` |

## 6. Clerk (autenticación)

El backend solo verifica el token; no emite tokens ni guarda contraseñas.

- SDK `clerk-backend-api` 7.2.0. `app/core/clerk.py` verifica el token en local con `verify_token_async`, la clave
  pública PEM (`CLERK_JWT_KEY`) y `authorized_parties` (`CLERK_AUTHORIZED_PARTIES`, contra el claim `azp`): sin red
  en cada petición. El front envía `Authorization: Bearer`; `api/deps.py` lo toma con `HTTPBearer(auto_error=False)`
  (el candado de `/docs`). No se usa `authenticate_request_async`: el token ya llega separado y así no se aceptan
  cookies `__session`. Si falta `CLERK_JWT_KEY`, `500` (error de configuración, no de token).
- Claims propios (Sessions → Customize session token, ~250 bytes de los 1,2 KB que Clerk deja): `external_id`, `rol`
  (`{{user.public_metadata.rol}}`), `email`, `email_verified`, `nombres` y `apellidos`. El rol sale **solo** de la
  metadata **pública** (solo se escribe desde el backend de Clerk); la `unsafe_metadata` la edita el usuario y nunca se
  lee. Solo `estudiante` y `docente` valen: cualquier otra cosa (nulo, lista, shortcode sin resolver) es «sin rol».
- `usuario_actual` (`api/deps.py`, `identificar`) tiene dos caminos y **nunca escribe**. Con `external_id` numérico (las
  cuentas del seed): busca el `usuario` por él y exige que su `clerk_user_id` sea el `sub`; si el token trae un `rol`
  válido, debe ser el único de la base. Sin `external_id` (nulo o vacío): busca el `usuario` por `sub` y exige un `rol`
  válido igual al de la base. `401`: falta el token o no es válido (con `WWW-Authenticate: Bearer`). `403`: sin `sub`,
  cuenta sin enlazar, `sub` distinto, rol que falta, distinto o sin su fila de subtipo (regla 9), o ambos roles. El
  `detail` no dice el motivo técnico.
- **Solo `GET /yo` crea** (`api/primer_ingreso.py`, `usuario_que_se_crea`): sin cuenta y con `rol` válido, exige
  `email_verified` (bool `True` o texto `"true"`) y un correo `@unac.edu.pe`, toma `pg_advisory_xact_lock`, relee por
  `sub` (cubre el doble ingreso y el código secuencial), rechaza con `403` un correo que ya es de una persona (no se
  vincula ni se duplica) y crea persona, subtipo, `usuario` y `usuario_rol` en una transacción con un solo `commit`
  (`IntegrityError` → rollback → `403`). Estudiante: `matricula.service.crear_estudiante` (plan vigente más reciente,
  sede única, `programacion.periodo_de_ingreso` (el periodo en curso y, en vacaciones, el siguiente; solo el estudiante lo
  pide): ese es su periodo de ingreso y su `AA`,
  así su primer ciclo es el 1; código `AA15210NNN` desde el 301, sin matrícula) y, en la misma transacción, su deuda
  del derecho de matrícula (`pagos.service.emitir_derecho_de_matricula`: monto y moneda del `concepto_pago`, nunca de un
  claim; código `{código}-{AA}{A|B}-0001`; emitida hoy y vence en `plazo_fin` o, si ya pasó, en hoy + 7 días; no repite). Docente: `identidad.service.crear_docente`
  (grado `Lic.`, el departamento de la estructura). Sin periodo de ingreso o sin el concepto, el estudiante recibe `503`
  («No hay una matrícula abierta. Inténtalo más tarde.»), con rollback y nada creado; el docente entra. El periodo lo
  siembra `app.seed.primer_ciclo` (SETUP §7); sin cupo, `409`. Con deuda no se completa la matrícula (regla 3). El correo debe ser ASCII y los nombres se recortan a 100. Quitar el `rol` en Clerk
  corta el acceso nuevo en ≤1 min (el token se renueva cada 60 s); el registro queda.
- Permisos: en el MVP, el permiso es el propio rol. Cada endpoint declara `requiere_rol("docente")` (alias
  `UsuarioActual` para leer a la persona). La regla 9 la combina `api/deps.py` con `identidad.service.es_docente` y
  `matricula.service.es_estudiante`: `identidad` no puede importar `matricula`. `GET /api/v1/yo` devuelve la persona
  y sus roles válidos; el front solo los usa para ocultar menús.
- Modo **Invite-only** (`restricted`): nadie se registra solo. El director crea el usuario en Clerk (correo
  `@unac.edu.pe` verificado, nombres y apellidos) y le escribe el `rol` en la metadata pública; la API no llama a Clerk
  (sin `CLERK_SECRET_KEY` en el servidor) y crea el registro en el primer ingreso (SETUP §7, «Dar de alta a alguien con
  rol»). Las cuentas de demo y reales siguen naciendo por `app.seed.clerk`, que sí crea el usuario de Clerk con su
  `external_id`, el correo verificado, su código como username y la contraseña de `DEMO_PASSWORD`, y su `usuario` y
  `usuario_rol` (con la organización raíz). Si la cuenta ya existe, le actualiza username y contraseña sin cerrar sus
  sesiones. Una invitación de Clerk no admite `external_id`.
- Se entra con **Google**, o con **código y contraseña**; el código enviado al correo sigue funcionando. Google solo
  deja entrar a cuentas que ya existen (Clerk lo vincula a la del mismo correo verificado). Los usuarios del alta con
  rol no tienen username: entran con Google o con correo y contraseña. El código del estudiante es
  `estudiante.codigo` (10 dígitos); el del docente (6 dígitos, desde `100001`) vive solo en Clerk, sin columna en la
  base. La API no distingue cómo entró: identifica a la persona por `external_id` o, sin él, por `sub`. La contraseña la guarda Clerk.
- Solo los dos usuarios de demostración (Alejandra Quispe y el Dr. Villanueva) tienen cuenta; el resto del seed son
  personas sin cuenta. Sus correos van en `DEMO_CORREO_ESTUDIANTE` y `DEMO_CORREO_DOCENTE` (solo en el `.env`): por
  ejemplo, alias de un buzón propio (`nombre+estudiante@unac.edu.pe`, `nombre+docente@unac.edu.pe`) o, sin buzón,
  direcciones `+clerk_test` (`demo+clerk_test@unac.edu.pe`): en una instancia de desarrollo con Test mode, Clerk no
  les envía correo y su código es siempre `424242`. La instancia de desarrollo limita la creación a 100 peticiones
  cada 10 segundos.
- `app.seed.clerk --docentes` crea la cuenta de todos los docentes (usuario `100001`… por orden de `persona.id`) y `app.seed.reales <csv>` la de cada estudiante real, sin contraseña (entra con código al correo): ambos usan `asegurar_cuenta` (busca por `external_id`, crea o actualiza, enlaza). Una instancia de Clerk de producción es un paso futuro (SETUP §7).
- El dominio `@unac.edu.pe` lo valida el backend (el comando lo exige): la lista de permitidos de Clerk no aplica en
  Invite-only.
- Riesgos: una sesión cerrada en Clerk sigue valiendo hasta que su token vence; si Clerk rota la clave, todo responde
  `401` hasta copiar la PEM nueva. Recargar el seed borra `usuario` y `usuario_rol` (`CASCADE`): hay que volver a
  correr `app.seed.clerk`, que encuentra las cuentas por `external_id` y no las duplica.
- Plan gratuito (Hobby): según el registro de cambios de Clerk (2026-02-05), 50 000 usuarios retenidos al mes.
  Reconfirmar en `clerk.com/pricing` antes de desplegar.

## 7. PDF y QR

WeasyPrint 70.0, Jinja2 3.1.6 y Segno 1.6.6 (tarjeta 0.11). La constancia (3.3) y el reconocimiento (9.3) usan
`constancias/pdf.py`; solo la constancia registra un `documento` con `constancias/service.py`.

| Decisión | Motivo |
|---|---|
| Plantillas Jinja2 en `constancias/templates/` con `PackageLoader("app.modules.constancias")` y `select_autoescape()` | autoescape: un nombre con `<` no rompe el HTML. `base.html` (A4, márgenes, DejaVu Sans, bloques `cabecera` y `contenido` y el QR si se pasa) es la que extienden la 3.3 (`constancia.html`) y la 9.3 (`reconocimiento.html`, que vacía la `cabecera`, fija su propio `@page` y usa colores en hex, sin variables del tema) |
| QR con `segno.make_qr(url).svg_inline(scale=4)`, incrustado con `\|safe` | SVG nítido al imprimir y sin archivos temporales; `make_qr` nunca genera un Micro QR, que no todos los celulares leen |
| URL del QR: `{VERIFICAR_URL_BASE}/{código}` (por defecto `http://localhost:5173/verificar`) | la página pública vive en el front y consulta `GET /api/v1/verificar/{código}`; al desplegar solo cambia la variable |
| `generar_pdf(plantilla, **datos)` corre `HTML(string=html).write_pdf()` con `asyncio.to_thread` | WeasyPrint bloquea; sin destino, `write_pdf()` devuelve los bytes |
| Código: `secrets.token_hex(8)` (16 hexadecimales, 64 bits al azar); unicidad por el `UNIQUE` de `documento` | imposible de adivinar por prueba y error; un choque (1 en 2⁶⁴) da `IntegrityError` (500) y basta con volver a pedirlo |
| `emitir_documento(session, matricula_id, *, usuario_id)` es idempotente: `INSERT … ON CONFLICT (matricula_id) DO NOTHING RETURNING` y, si no insertó, lee la fila; devuelve el `Documento`; no hace `commit`. Solo la primera vez llama a `auditoria.registrar` (`crear`, tabla `documento`, `registro_id` = la matrícula) | cada descarga reutiliza el código y dos pedidos a la vez no fallan; el commit lo hace quien llama. `emitido_en` sale de `ahora()`. El `RETURNING` dice si fue la primera vez, sin otra consulta |
| `GET /api/v1/matricula/{periodo}/constancia` (solo estudiante; de cualquier periodo con matrícula completada): `matricula.service.datos_constancia` (cursos, créditos y bloques; busca el periodo con `programacion.service.periodo_por_codigo`; `SinMatriculaCompletada` → `404`) y `constancias.service.constancia_pdf` (titular, `emitir_documento`, QR, `generar_pdf` y `commit`; devuelve los bytes y el nombre `Constancia_Matricula_{periodo}_{número}.pdf`) | `matricula` no importa de `constancias`, que está arriba; el router no tiene reglas. La respuesta es `application/pdf` con `Content-Disposition: inline`; `/docs` la lista con `responses=` porque un `Response` directo no aparece solo |
| `GET /api/v1/estudiante/merito/{periodo}/reconocimiento` (solo estudiante): `constancias.service.reconocimiento_pdf` resuelve el código con `programacion.periodo_por_codigo`, pide el puesto a `evaluacion.merito.merito_de` y el código de estudiante a `matricula.service.codigo_de`; `puesto > 3`, `None` o periodo inexistente → `SinReconocimiento` → un solo `404`. Solo lee: sin `documento`, sin auditoría y sin `commit` | el N.º de registro se deriva (`OM-{periodo}-{puesto:03d}-{código}`): con empate dos alumnos comparten puesto y el código los distingue |
| `GET /api/v1/verificar/{código}` en `api/router.py`, **sin Clerk**: solo `titular` y `emitido_en` (hora de Lima); `404` si no existe o está mal escrito | quien escanea no tiene sesión; ningún otro dato personal. `constancias` pide el estudiante a `matricula.service.estudiante_de` y el nombre a `identidad.service.nombre_completo` |
| `Dockerfile` de una etapa sobre `ghcr.io/astral-sh/uv:python3.13-trixie-slim` con `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core`, `uv sync --locked --no-dev` y `CMD` `sh -c "alembic upgrade head && exec fastapi run"` (migra y luego sirve; `exec` deja a la API como proceso 1) | WeasyPrint necesita Pango y HarfBuzz; la imagen slim no trae fuentes. `.dockerignore` deja fuera `.env`, `.venv`, `tests` y `*.csv` (el CSV de reales no entra en la imagen). Unos 594 MB en disco (139 MB comprimida). El CI no la construye: la construye Render al desplegar |

La fuente del PDF es DejaVu Sans (decidido en la 3.3; Atkinson Hyperlegible Next obligaría a guardar la fuente en el repo
y probarla en Docker y CI, para una hoja que casi no se lee en pantalla). `base.html` pide `"DejaVu Sans", sans-serif`: si
la máquina del developer no la tiene, usa la sans-serif del sistema y el PDF puede verse distinto que en Docker y en el CI.

## 8. Archivos (Cloudinary)

SDK `cloudinary` 1.47.0 (tarjeta 0.13). La BD guarda solo los metadatos en `material` ([MODELO-DATOS.md](MODELO-DATOS.md) §8);
el primer uso es `POST /api/v1/secciones/{seccion_id}/material` (sílabo o archivo de una semana); la tarjeta 7.2 suma `GET /api/v1/docente/material`, `POST /api/v1/secciones/{seccion_id}/material/enlaces`, `PATCH` y `DELETE /api/v1/material/{id}`.

| # | Decisión | Motivo |
|---|---|---|
| 1 | **Privados**: se suben con `type="authenticated"`; la URL la firma el backend con `cloudinary_url(public_id, resource_type="raw", type="authenticated", sign_url=True, secure=True)` y no vence. Solo se entrega a quien tiene permiso | con `type=upload` cualquiera con el enlace ve el archivo; el tipo se elige al subir (cambiarlo obliga a resubir). La firma necesita el `api_secret`: solo en el servidor. `private_download_url` vence, pero no usa la CDN |
| 2 | **El archivo pasa por el backend**: `multipart/form-data` → validar → SDK → fila | una sola petición y la validación queda en el backend; la subida directa del navegador obligaría a verificar después |
| 3 | Todo como `resource_type="raw"` y `public_id = material/<token_hex(8)>.<ext>` | son documentos, sin transformaciones; en `raw` la extensión va en el `public_id` y el archivo baja con ella |
| 4 | **Formatos**: archivo = PDF, PPTX, DOCX, XLSX o ZIP; sílabo = solo PDF. Se revisan la extensión y la firma (`%PDF-` o `PK\x03\x04`, porque los de Office son ZIP). Tope 10 MB (el de `raw` en el plan Free de Cloudinary; igual que el CHECK) y no vacío | la extensión sola se falsifica; los textos de error son los del lienzo con el tope en 10 MB (el lienzo de claude.ai, versión 1796616865-0dfb, dice 50) |
| 5 | `formato` = la extensión validada, en minúsculas | Cloudinary no devuelve `format` en `raw` |
| 6 | El SDK es síncrono: cada llamada de red va con `asyncio.to_thread`. Además lee el archivo entero en memoria (`file.read()`): hasta 10 MB por subida | no bloquear el bucle async (como WeasyPrint, sección 7) |
| 7 | `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET` son campos opcionales de `Settings`; `core/archivos.py` llama a `cloudinary.config(...)` con ellas en cada uso. Sin alguna, `500` | el SDK solo lee las variables del entorno, no del `.env`; configurar en cada uso deja que las pruebas las cambien |
| 8 | `core/archivos.py`: `subir(archivo, public_id)`, `borrar(public_id)` y `url_firmada(public_id)`; los errores son `cloudinary.exceptions.Error` | cliente de un servicio externo, como `core/clerk.py`; las reglas quedan en `programacion/service.py` |
| 9 | **Orden sin huérfanos**: validar → buscar duplicados en la BD → subir → `INSERT` + auditoría → `commit`. Si Cloudinary falla: `502` y nada en la BD. Si la BD falla después de subir: `borrar()` y se relanza (`409` si es un duplicado que entró a la vez, `500` si no) | los duplicados se ven antes de subir, así casi nunca hay que borrar. Si también falla el borrado, queda un huérfano en Cloudinary y su `public_id` va al log |
| 10 | **El sílabo se reemplaza**: el `POST` del sílabo, si la sección ya tiene uno, sube el nuevo, actualiza la fila (mismo `id`, auditoría `actualizar`) y después borra el archivo anterior; si ese borrado falla, el `public_id` va al log. Quitar un archivo borra la fila (auditoría `eliminar`) y luego el de Cloudinary, con el mismo log | primero la BD: una fila sin archivo es peor que un archivo sin fila. Un sílabo nunca se renombra ni se quita (`422`) |
| 11 | **Enlaces y grabaciones** (`tipo` `enlace` o `grabacion`) no llevan archivo: van por JSON, sin columnas `cloudinary_*`, y su `url` es la propia (la de archivos y sílabo es la firmada) | no tienen nada que subir ni que borrar |
| 12 | `GET /api/v1/docente/material` lo arma `evaluacion/service.py` (`material_del_docente`); las consultas viven en `programacion` (`secciones_del_docente`, `temas_de_secciones`, `material_de_secciones`) | `programacion` no puede importar `evaluacion` (nombres de unidad) y `evaluacion` sí importa `programacion`, `planes_estudio` e `identidad`; las funciones de `programacion` le sirven también a la vista del estudiante |
| 14 | `GET /api/v1/estudiante/material` (4.3) lo arma `evaluacion.service.material_del_estudiante` con el mismo armado de secciones que el del docente, y suma el nombre de cada docente. Permiso: `requiere_rol("estudiante")` y solo las secciones de `matricula.service.secciones_matriculadas` (matrícula `completado` del periodo en curso; un borrador no cuenta). Sin parámetros | la alumna sale del token: nadie puede pedir una sección ajena |
| 13 | `uv run python -m app.seed.cloudinary` sube un PDF ficticio como sílabo de las tres secciones del lienzo, con `public_id` fijo `material/silabo-<curso>-<sección>.pdf`; salta las que ya lo tienen. Por confirmar con Cloudinary real: que subir de nuevo el mismo `public_id` (tras vaciar la BD con `app.seed`) lo sobrescriba (es lo que hace el valor por defecto de `overwrite`) | `app.seed` vacía la BD, no Cloudinary; con `public_id` fijo no deberían quedar huérfanos. No entra en `app.seed` ni en pytest: usa la red |

El permiso de los endpoints de escritura: `requiere_rol("docente")` y la sección debe ser suya (`PATCH` y `DELETE` parten del
material y miran su sección); si no existe o es ajena, `403` sin decir cuál. En pruebas no hay red: `tests/api/test_material.py` reemplaza `cloudinary.uploader.upload` y `destroy` con
`monkeypatch` y fija las tres variables de prueba.

## 9. Qué existe hoy y qué viene

**Hoy (esqueleto, fase 0):** `app/main.py` (lifespan que cierra las actas vencidas al arrancar, sin impedir que la API
suba si la BD no responde, y cierra el engine; CORS), `app/api/router.py`
(`GET /api/v1/salud`, `GET /api/v1/yo`, el público `GET /api/v1/verificar/{codigo}`,
`POST /api/v1/secciones/{seccion_id}/material`, `GET` y `PUT /api/v1/matricula`, `POST /api/v1/matricula/completar`, `GET /api/v1/estudiante/inicio`, `GET /api/v1/docente/inicio`, `GET /api/v1/estudiante/cursos`, `GET /api/v1/estudiante/merito`, `GET /api/v1/estudiante/merito/{periodo}/reconocimiento`, `GET /api/v1/estudiante/material`, `GET /api/v1/estudiante/asistencia`, `GET /api/v1/estudiante/horario/excel`, `GET /api/v1/estudiante/calificaciones` y `GET /api/v1/matricula/{periodo}/constancia`), `app/api/pagos.py` (`GET /api/v1/estudiante/deuda`, `POST /api/v1/estudiante/deudas/{deuda_id}/pagar` y `POST /api/v1/pagos/webhook`), `app/api/docente.py` (`GET /api/v1/docente/secciones`, `GET /api/v1/secciones/{seccion_id}/alumnos` y `GET` y `PUT /api/v1/secciones/{seccion_id}/formula`, `GET` y `PUT /api/v1/secciones/{seccion_id}/notas` `GET /api/v1/secciones/{seccion_id}/notas/excel`, `GET /api/v1/secciones/{seccion_id}/sesiones`, `GET` y `PUT /api/v1/secciones/{seccion_id}/sesiones/{horario_id}/{semana}` y `POST /api/v1/secciones/{seccion_id}/unidades/{numero}/publicar`, solo docente; una sección ajena o inexistente da `403` y un id fuera de 1 a 2^63 - 1, `422`), `app/api/deps.py` (`SesionBD`, `claims_del_token`, `usuario_actual`,
`UsuarioActual` y `requiere_rol`), `app/core/config.py` (`Settings`: `database_url`, `cors_origins`, `fecha_demo`,
`clerk_secret_key`, `clerk_jwt_key`, `clerk_authorized_parties`, `demo_correo_estudiante`, `demo_correo_docente`,
`demo_password`, `verificar_url_base`, `cloudinary_cloud_name`, `cloudinary_api_key` y `cloudinary_api_secret`), `app/core/archivos.py` (`subir`, `borrar`, `url_firmada`),
`app/core/clerk.py` (`verificar_token`), `app/core/fecha.py` (`LIMA`, `hoy()` y `ahora()`), `app/core/excel.py` (`generar_xlsx`) y `app/core/db.py` (engine con `pool_pre_ping`, `session_factory` y `Base`, con convención de nombres e `int` →
`BIGINT`, `datetime` → `timestamptz`); los 10 módulos con sus modelos (`__init__.py` y `models.py`, sin
`relationship()`), más `estructura_academica/service.py` (`nombre_sede`, `nombres_de_aulas`); `planes_estudio/service.py` (`cursos_del_plan`, `nombre_plan`, `nombres_de_cursos`, `codigos_de_cursos`); `identidad/service.py` (`buscar_usuario`, `es_docente`, `enlazar_usuario`, `nombre_completo`, `nombres_de_docentes`, `nombres_con_apellidos`, `usuario_id_de`) y `schemas.py`
(`Yo`); `matricula/service.py` (`es_estudiante`, `estudiante_de`, `codigo_de`, `ver_matricula`, `guardar_borrador`, `completar`, `Acceso`, `Congelada`, `inicio_estudiante`, `datos_constancia`, `cursos_del_estudiante`, `horario_xlsx`, `alumnos_de_seccion`, `secciones_matriculadas`, `detalles_matriculados` y `contar_alumnos`), `schemas.py` (`Matricula`, `Borrador`, `InicioEstudiante`, `DatosConstancia`, `CursosEstudiante`, `AlumnoMatriculado`) y `exceptions.py`; `pagos/service.py` (`tiene_deuda`, `estado_de_cuenta`, `iniciar_pago`, `registrar_aviso`), `schemas.py` (`DeudaEstudiante` y sus partes, `EnlaceDePago`) y `exceptions.py`; `identidad/service.py` (`cliente_de_pagos`); `auditoria/service.py` (`registrar`); `programacion/service.py` (`subir_material`, `agregar_enlace`, `renombrar_material`, `quitar_material`, `secciones_del_docente`, `temas_de_secciones`, `material_de_secciones`, `periodo_de_matricula`, `periodo_actual`, `periodo_por_codigo`, `periodos_por_id`, `secciones_por_id`, `clases_programadas`, `periodos_entre`, `secciones_de`, `cursos_de_secciones`, `bloquear_secciones`, `estado_clase`, `grupos_de_secciones`, `calendario_del_periodo`, `inicio_docente`, `seccion_del_docente`, `dias_de_secciones`, `bloques_por_seccion`, `fechas_limite`, `horarios_de_seccion`, `bloques_del_alumno`), `schemas.py`
(`MaterialSubido`, `NuevoEnlace`, `EnlaceAgregado`, `TituloNuevo`, `MaterialRenombrado`, `MaterialDeSeccion`, `PeriodoMatricula`, `PeriodoEnCurso`, `PeriodoProgramado`, `SeccionDictada`, `SeccionPropia`, `BloquesDeSeccion`, `HorarioDeSeccion`, `HorariosDeSeccion`, `Bloque`, `ClaseProgramada`, `SeccionOfertada`, `ClaseDeHoy`, `InicioDocente`; `ClaseDeHoy` es de `programacion` y `matricula` la importa) y `exceptions.py`;
`evaluacion/service.py` (`material_del_docente`, `material_del_estudiante`, `selector_de_secciones`, `alumnos_con_notas`) y `schemas.py` (`MaterialDocente`, `MaterialEstudiante`, `SeccionesDocente`, `NotasDeSeccion` y sus partes), y `evaluacion/formula.py` (`formula_de_seccion`, `guardar_formula`, el catálogo y sus esquemas y excepciones) `evaluacion/notas.py` (`registro_de_notas`, `guardar_notas`, `notas_xlsx`, sus esquemas y excepciones), `evaluacion/publicacion.py` (`publicar_unidad`) y `evaluacion/actas.py` (`cerrar_actas_vencidas`, `acta_cerrada`; `app/main.py` la llama al arrancar); `asistencia/service.py` (`asistencia_de_seccion`, `esta_inhabilitado`), `asistencia/sesiones.py` (`sesiones_de_seccion`, `sesion_de_seccion`, `guardar_sesion`, `MarcasNuevas`, `SesionBloqueada`, `MarcasInvalidas`) y `schemas.py` (`AsistenciaDeSeccion`, `Sesion`, `SesionesDeSeccion`, `SesionDetalle`, `AlumnoDeSesion`, `AsistenciaEstudiante` y sus partes) y `asistencia/estudiante.py` (`asistencia_del_estudiante`, que usa `matricula.detalles_matriculados` y `programacion.bloques_del_alumno`); `constancias/pdf.py` (`qr_svg`, `renderizar`, `generar_pdf`), `constancias/templates/` (`base.html`, `constancia.html`, `reconocimiento.html`), `constancias/service.py`
(`emitir_documento`, `constancia_pdf`, `reconocimiento_pdf`, `verificar`), `schemas.py` (`Verificacion`) y `exceptions.py` (`SinReconocimiento`); `migrations/` con las migraciones de las 34 tablas vigentes de
[MODELO-DATOS.md](MODELO-DATOS.md), la inicial, la que baja el tope de `material.bytes` a 10 MB (`9083c8378926`), la que crea los pagos y borra la deuda fija (`20e8a25b6315`), y el plugin `alembic.ext.checkconstraint_byname`; `app/seed/` (`datos`, `estructura`,
`personas`, `programacion`, `matricula`, `evaluacion` y los comandos `clerk`, `cloudinary`, `produccion`, `reales` y `primer_ciclo`: ver SETUP §7); `tests/conftest.py` (base
`_test`, migración, la sesión `sesion_demo` y las fixtures `matricula_2026b_alejandra`, `en_borrador`, `cuentas`, `documentos_limpios`, `villanueva`, `secciones_2026b`, `fijar_deuda` y `claves_falsas`), `tests/api/test_salud.py`, `tests/api/test_yo.py`,
`tests/api/test_verificar.py`, `tests/api/test_material.py`, `tests/api/test_docente_material.py`, `tests/api/test_estudiante_material.py`, `tests/api/test_docente_secciones.py`, `tests/api/test_formula.py`, `tests/api/test_notas.py`, `tests/api/test_publicar.py`, `tests/modules/evaluacion/test_publicacion.py`, `tests/api/test_material_enlaces.py`, `tests/api/test_material_editar.py`, `tests/api/conftest.py`, `tests/api/test_matricula.py`, `tests/api/test_estudiante_inicio.py`, `tests/api/test_estudiante_deuda.py`, `tests/api/test_pagar.py`, `tests/api/test_webhook_pagos.py`, `tests/core/test_pasarela.py`, `tests/api/test_docente_inicio.py`, `tests/api/test_estudiante_cursos.py`, `tests/api/test_estudiante_horario.py`, `tests/api/test_constancia.py`, `tests/api/test_reconocimiento.py`, `tests/modules/{estructura_academica,planes_estudio,programacion}/test_service.py`, `tests/modules/programacion/test_inicio_docente.py`, `tests/modules/matricula/{test_inicio,test_constancia,test_alumnos,test_detalles}.py`, `tests/modules/identidad/test_service.py`, `tests/modules/evaluacion/test_service.py`, `tests/api/test_asistencia_sesiones.py`, `tests/api/test_estudiante_asistencia.py`, `tests/modules/asistencia/test_service.py`, `tests/modules/auditoria/test_auditoria.py`,
`tests/modules/constancias/test_service.py`, `tests/modules/constancias/test_reconocimiento.py`, `tests/core/test_fecha.py`, `tests/core/test_excel.py`, `tests/seed/test_seed.py`, `tests/seed/test_cloudinary.py`, `tests/seed/test_produccion.py`, `tests/seed/test_primer_ciclo.py`, `tests/modules/pagos/test_emitir.py` y `tests/test_migracion.py`;
`docker-compose.yml`; `Dockerfile`, `.dockerignore` y `render.yaml`; `.github/workflows/ci.yml` (en cada PR: instala Pango, HarfBuzz y
DejaVu, y corre ruff, pyright, lint-imports, la migración arriba, abajo y arriba más `alembic check`, y pytest con PostgreSQL de servicio). Dependencias: `fastapi[standard]`, `pydantic-settings`,
`sqlalchemy[asyncio]`, `asyncpg`, `alembic`, `clerk-backend-api`, `stripe[async]`, `weasyprint`, `jinja2`, `segno`, `openpyxl`, `cloudinary` y, de desarrollo, `pytest`, `httpx`, `ruff`, `pyright`, `import-linter`.

**Viene:** el inicio de sesión en el front (0.7), el resto de cada módulo (`router.py`, `service.py`, `schemas.py`, `exceptions.py` y
`relationship()`) con su primer endpoint y
el front de publicar notas (6.3). El orden por fases está en [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 10. Pendiente

- Qué módulos pasan a pyright `strict`.
- Cupos concurrentes en la matrícula: evitar que dos estudiantes tomen el último cupo (transacciones o restricciones en la BD).
- Dónde van los routers de módulo antes del primero (fase 2): el ejemplo de SETUP §5 pone `modules/<m>/router.py` e
  importa `app.api.deps`, pero el contrato de capas lo prohíbe (`modules` está debajo de `api`). Hay que llevarlos a
  `app/api/` o cambiar el contrato. Mientras tanto, los endpoints del docente que unen dos módulos (`docente.py`) van
  en `app/api/`.
- El acta es **perezosa**: no hay planificador, se crea al arrancar la API y al leer o escribir las notas de una sección
  (`actas.cerrar_actas_vencidas`). Las tarjetas que muestren el acta o lo que depende de ella (8.1 y 9.x) deben llamar a
  `cerrar_actas_vencidas` o derivar el cierre del calendario (`fin_unidad` de la U4 anterior a `hoy()`), no leer la tabla
  `acta` a pelo (la 8.1 deriva el cierre del calendario, sin escribir).
