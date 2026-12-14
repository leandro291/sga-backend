# SETUP · sga-backend

API del SGA en Python + FastAPI + PostgreSQL. La consume [sga-frontend](https://github.com/leandro291/sga-frontend).
La autenticación la hace Clerk: este servicio solo verifica el token, no guarda contraseñas.
Cómo está hecho: [ARCHITECTURE.md](ARCHITECTURE.md). Qué hace el sistema: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).

## 1. Requisitos

| Herramienta | Versión | Nota |
|---|---|---|
| Python | 3.13 (fijado con `uv python pin`) | uv lo instala si falta |
| uv | la última estable | entorno, dependencias y comandos |
| Docker + Docker Compose | recientes | PostgreSQL local y la imagen de la API (§7) |
| Git + GitHub CLI (`gh`) | recientes | ramas y PR |
| Pango y HarfBuzz | las de la distribución | WeasyPrint las carga al importarse; sin ellas, `import weasyprint` falla y pytest se cae |

En Debian o Ubuntu: `sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0` (el PDF usa la fuente
sans-serif del sistema). En otro sistema, la guía de instalación de WeasyPrint.

## 2. Crear el proyecto (una sola vez)

```bash
uv init --app .            # dentro del repo clonado
uv python pin 3.13
uv add "fastapi[standard]"
```

`fastapi[standard]` incluye Uvicorn y el comando `fastapi`.

## 3. Dependencias

Se añaden cuando la primera feature las necesite (YAGNI). Lista decidida:

| Paquete | Para qué |
|---|---|
| `fastapi[standard]` | framework web, Uvicorn y CLI `fastapi dev` |
| `pydantic-settings` | configuración desde variables de entorno |
| `sqlalchemy[asyncio]` + `asyncpg` | ORM asíncrono sobre PostgreSQL |
| `alembic` | migraciones (plantilla async) |
| `clerk-backend-api` | verificar el token de sesión de Clerk |
| `weasyprint` + `jinja2` | PDF de constancias desde HTML |
| `segno` | código QR en SVG para las constancias |
| `openpyxl` | exportar horario y notas a Excel |
| `cloudinary` | subir el sílabo y el material, y firmar su URL de descarga |
| `stripe[async]` | pagos en modo prueba: cliente, página de pago (Checkout) y firma del aviso |
| dev: `pytest`, `httpx` | pruebas contra la app (con `AsyncClient`) |
| dev: `ruff`, `pyright`, `import-linter` | lint y formato, tipos, límites entre módulos |

Instalado hoy:

```bash
uv add pydantic-settings "sqlalchemy[asyncio]" asyncpg alembic
uv add clerk-backend-api   # 7.2.0: verificación local del token y API de usuarios
uv add weasyprint jinja2 segno   # 70.0, 3.1.6 y 1.6.6: PDF y QR (necesitan Pango, §1)
uv add openpyxl   # 3.1.5: Excel de horario y notas
uv add cloudinary   # 1.47.0: sílabo y material (síncrono: va con asyncio.to_thread)
uv add "stripe[async]"   # 17.1.0: pagos en modo prueba
uv add --dev pytest httpx ruff pyright import-linter
```

El seed no usa Faker: solo `random` de la biblioteca estándar.

## 4. Arquitectura de carpetas

Módulos por dominio con dependencias solo hacia abajo (`main | seed` → `api` → `modules` → `core`). El árbol, los
módulos, sus reglas y los contratos de import-linter están en [ARCHITECTURE.md](ARCHITECTURE.md).

## 5. Ejemplo: cómo se construye un endpoint

`GET /api/v1/horarios/mio` en el módulo `programacion`.

```python
# app/modules/programacion/schemas.py
from pydantic import BaseModel

class ClaseOut(BaseModel):
    id: int
    curso: str
    dia: str
    inicio: str
```

```python
# app/modules/programacion/service.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from .models import Horario

async def listar_horario(session: AsyncSession, persona_id: int) -> list[Horario]:
    stmt = select(Horario).where(Horario.persona_id == persona_id).order_by(Horario.dia, Horario.inicio)
    return list((await session.scalars(stmt)).all())
```

```python
# app/modules/programacion/router.py
from fastapi import APIRouter
from app.api.deps import SesionBD, UsuarioActual
from . import service
from .schemas import ClaseOut

router = APIRouter(prefix="/horarios", tags=["horarios"])

@router.get("/mio", response_model=list[ClaseOut])
async def mi_horario(session: SesionBD, usuario: UsuarioActual):
    return await service.listar_horario(session, usuario.persona_id)
```

```python
# app/api/router.py
from fastapi import APIRouter
from app.modules.programacion.router import router as programacion

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(programacion)
```

`SesionBD` y `UsuarioActual` son alias `Annotated[..., Depends(...)]` definidos en `app/api/deps.py`.

## 6. Configuración inicial

**`pyproject.toml`**

```toml
[tool.fastapi]
entrypoint = "app.main:app"

[tool.ruff.lint]
select = ["E", "F", "UP", "B", "SIM", "I", "ASYNC"]

[tool.pyright]
typeCheckingMode = "standard"
```

Los contratos de import-linter están en [ARCHITECTURE.md](ARCHITECTURE.md#4-import-linter).

**Base de datos** (`app/core/db.py`): `create_async_engine(settings.database_url, pool_pre_ping=True)` y
`async_sessionmaker(engine, expire_on_commit=False)`; una sesión por petición entregada con `Depends`.
Las relaciones se cargan de forma explícita (`selectinload`): no hay carga perezosa en async.

**Migraciones**: `uv run alembic init -t async migrations`. El registro de todos los modelos va en `migrations/env.py`.

**`.env.example`** (se versiona; `.env` no):

```
DATABASE_URL=postgresql+asyncpg://sga:sga@localhost:5432/sga
CORS_ORIGINS=http://localhost:5173
FECHA_DEMO=2026-12-03
CLERK_SECRET_KEY=
CLERK_JWT_KEY=
CLERK_AUTHORIZED_PARTIES=http://localhost:5173
DEMO_CORREO_ESTUDIANTE=
DEMO_CORREO_DOCENTE=
DEMO_PASSWORD=
VERIFICAR_URL_BASE=http://localhost:5173/verificar
# Cloudinary: Console › Settings › API Keys
CLOUDINARY_CLOUD_NAME=
CLOUDINARY_API_KEY=
CLOUDINARY_API_SECRET=
# Stripe en modo prueba (SETUP, «Pagos con Stripe»)
STRIPE_SECRET_KEY=
STRIPE_WEBHOOK_SECRET=
PAGOS_URL_RETORNO=http://localhost:5173/deudas
```

`VERIFICAR_URL_BASE` es la página pública del front que verifica un documento: el QR del PDF lleva a
`{VERIFICAR_URL_BASE}/{código}`. Opcional; al desplegar, se cambia por la URL pública del front.

`FECHA_DEMO` es el día que la demo toma como «hoy» (el seed lo exige dentro de 2026B, del 31-08 al 19-12-2026). Vacía en el
`.env` o sin la línea, «hoy» es la fecha real de Lima. El código lee «hoy» solo con `hoy()` (`app/core/fecha.py`).
Con `2026-12-03` la matrícula 2026B de Alejandra está congelada (se habilita la 2027A al vencer la U4, el 19-12):
para ver o armar la matrícula 2027A, usa `FECHA_DEMO=2026-12-19`, el último día de 2026B. Ese día Alejandra ya
tiene ISEE501, 502 y 504 desaprobados (notas 10, 8 y 8), así que ISEE602, 603 y 605 no salen en su lista y el borrador 2027A
del seed (que trae ISEE602 y 603) no se puede matricular sin cambiar sus secciones.

**Clerk**: `verify_token_async` con `jwt_key` (la PEM de `CLERK_JWT_KEY`, verifica sin red) y `authorized_parties`
(`CLERK_AUTHORIZED_PARTIES`, separados por comas). Una cuenta con claim `external_id` numérico (las del seed) se
identifica con él; sin `external_id`, se identifica por el `sub` y exige el claim `rol` (§7, «Dar de alta a alguien con
rol»); si falta lo que toca, `403`. `CLERK_SECRET_KEY` y `DEMO_PASSWORD` (la contraseña de las dos cuentas de demo) solo las
usa el comando de las cuentas de demo; nunca van en git.
Todas son opcionales: la app y pytest arrancan sin ellas (sin `CLERK_JWT_KEY`, una petición con token responde `500`).
Toda línea del `.env` debe ser un campo de `Settings`: una variable desconocida impide arrancar. Detalle en
[ARCHITECTURE.md](ARCHITECTURE.md) §6.

**Cloudinary**: `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET` se copian de Console ›
Settings › API Keys, solo en el `.env` (`CLOUDINARY_API_SECRET` es secreto). En una cuenta nueva, en Console › Settings › Security hay que
activar «Allow delivery of PDF and ZIP files»: sin eso, en el plan gratuito la subida funciona pero la descarga de PDF y
ZIP falla (en la cuenta del proyecto ya está activado). El plan Free acepta archivos `raw` de hasta 10 MB: por eso el
tope de material es 10 MB. Las tres `CLOUDINARY_*` son opcionales: sin ellas, la app y pytest arrancan (subir material
responde `500`). Detalle en [ARCHITECTURE.md](ARCHITECTURE.md) §8.

**Stripe**: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` y `PAGOS_URL_RETORNO` (ver «Pagos con Stripe», §7). Las
claves son opcionales: sin ellas, la app y pytest arrancan y solo «Pagar» y el webhook responden `503`.

**ENTORNO**: `desarrollo` (por defecto) o `produccion`. Con `produccion`, `sembrar()` (lo que corre `python -m app.seed`) termina con un mensaje sin tocar la base (vacía toda la base: no debe correr en producción). Lo demás no cambia; los comandos de producción (`produccion`, `reales`, `clerk`, `cloudinary`) no leen `ENTORNO`.

**CORS**: `CORSMiddleware` con los orígenes de `CORS_ORIGINS` (el servidor de Vite en desarrollo).

### Base en Neon

- La cadena es `postgresql+asyncpg://…?ssl=require`: asyncpg no acepta `sslmode` ni `channel_binding`, así que de la
  que da Neon se cambia el esquema, se quita `channel_binding` y `sslmode=require` pasa a `ssl=require`.
- Usa la conexión directa (host sin `-pooler`).
- Guárdala fuera del repo y expórtala como `DATABASE_URL` junto a `ENTORNO=produccion`, solo en esa terminal. Nunca en el `.env`: lo usan
  las pruebas y el seed de demo. En esa terminal no corras `pytest` (tomaría la URL exportada).
- Neon suspende el cómputo sin actividad y cierra las conexiones: el engine usa `pool_pre_ping` y abre otra.

## 7. Comandos

| Comando | Qué hace |
|---|---|
| `docker compose up -d` | levanta PostgreSQL |
| `uv run fastapi dev` | API con recarga en http://localhost:8000 (docs en `/docs`) |
| `uv run alembic upgrade head` | aplica migraciones |
| `uv run python -m app.seed` | **vacía** la BD (se niega si `ENTORNO=produccion`) de `DATABASE_URL` (ya migrada) y la llena con datos ficticios, en una transacción; los `id` salen iguales cada vez; imprime las filas por tabla |
| `uv run python -m app.seed.clerk` | crea en Clerk (si faltan) las cuentas de Alejandra Quispe y del Dr. Villanueva, les pone su código y su contraseña, y las enlaza (`usuario` y `usuario_rol`); se puede repetir sin duplicar (las que ya existen se actualizan); **hay que volver a correrlo después de cada `app.seed`** |
| `uv run python -m app.seed.cloudinary` | sube un PDF ficticio como sílabo de las tres secciones del lienzo (las del Dr. Villanueva) con `public_id` fijo `material/silabo-<curso>-<sección>.pdf`; salta las que ya tienen sílabo, así que se puede repetir; usa Cloudinary de verdad (necesita las tres `CLOUDINARY_*`) y **hay que repetirlo tras cada `app.seed`** |
| `uv run python -m app.seed.clerk --docentes` | lo mismo para **todos los docentes** de la base (en vez de las dos cuentas de demo): usuario `100001`, `100002`… por orden de `persona.id` y contraseña `DEMO_PASSWORD`; no pide los `DEMO_CORREO_*` |
| `uv run python -m app.seed.cloudinary --todas` | sube el sílabo genérico de **todas** las secciones del periodo en curso que no lo tienen (`material/produccion-silabo-<curso>-<sección>.pdf`); se puede repetir |
| `uv run python -m app.seed.produccion --inicio AAAA-MM-DD [--docentes]` | seed **sin vaciar** (se niega si hay personas o periodos): estructura, un periodo que empieza ese lunes, 4 docentes, 7 secciones del ciclo 1 y 70 estudiantes ficticios; ver «Probar el seed sin tocar el demo» |
| `uv run python -m app.seed.reales <archivo.csv>` | da de alta a los estudiantes reales de un CSV (hasta 12); ver la misma sección |
| `uv run python -m app.seed.primer_ciclo --inicio AAAA-MM-DD [--turnos N]` | **sin vaciar**: crea el periodo siguiente (lunes de `--inicio`) con su calendario y, por turno, las 7 secciones del ciclo 1 (22 cupos cada una); si ya están, no cambia nada; ver «Sembrar el primer ciclo del siguiente periodo» |
| `uv run python -m app.seed.avanzados <csv>` | **sin vaciar**: convierte a hasta 4 estudiantes que ya tienen cuenta y están en ciclo 1 de 2026B en alumnos de ciclo 5 (historial ficticio 2024B a 2026A, deuda pagada); `--borrar <csv>` borra a esas personas; ver «Alumnos avanzados» |
| `docker compose exec db createdb -U sga sga_test` | crea la base de pruebas, una sola vez |
| `uv run pytest` | pruebas sobre `sga_test` (la migra sola; no toca `sga`) |
| `uv run ruff check . && uv run ruff format --check .` | lint y formato |
| `uv run pyright` | tipos |
| `uv run lint-imports` | verifica los límites entre capas y módulos |
| `docker build -t sga-backend .` | construye la imagen de la API (Python 3.13, Pango, HarfBuzz y DejaVu); `.dockerignore` deja fuera `.env`, `.env.*` salvo `.env.example`, `.venv`, `tests` y todo `*.csv`. Para correrla: `docker run -p 8000:8000 --env-file .env sga-backend` (con un `DATABASE_URL` alcanzable desde el contenedor). Al arrancar **aplica las migraciones** a esa base; escucha en `PORT` (8000 sin la variable) |

**Clerk: pasos manuales (una vez).** En el Dashboard de la instancia de desarrollo `app_3N9VmMDn1ZDtAEE2jGBCGAOCDaB`:

1. **User & authentication → Access mode**: **Invite-only** (`restricted`). Sin esto, cualquiera con Google puede
   crearse una cuenta (la API le respondería `403`).
2. **User & authentication → Username**: activar el username y «Sign-in with username», dejarlo **opcional** (obligatorio
   le pediría uno a las cuentas al entrar) y, en sus ajustes, permitir usernames **solo numéricos** (el username es el
   código: 10 dígitos el estudiante, 6 el docente).
3. **User & authentication → Password**: comprobar que está activa.
4. **SSO connections → Google**: «Enable for sign-up and sign-in» activo y «Use custom credentials» apagado (en
   desarrollo Clerk presta sus credenciales; producción pide propias). Google solo deja entrar a cuentas que ya
   existen: Clerk lo vincula a la del mismo correo verificado.
5. **User & authentication → Email**: «Sign-in with email» con «Email verification code» sigue activo.
6. **Sessions → Customize session token**: reemplazar por (una sola línea, ~250 bytes; Clerk deja 1,2 KB) y guardar.
   Hacerlo **antes** de desplegar esta versión: la API anterior ignora los claims extra.

   ```json
   {"external_id": "{{user.external_id}}", "rol": "{{user.public_metadata.rol}}", "email": "{{user.primary_email_address}}", "email_verified": "{{user.email_verified}}", "nombres": "{{user.first_name}}", "apellidos": "{{user.last_name}}"}
   ```
7. **Settings**: comprobar que **Test mode** está activo (en desarrollo viene activo).
8. **API keys**: en el `.env` (nunca en git), la Secret key va a `CLERK_SECRET_KEY` y «Show JWT public key → PEM Public
   Key» va a `CLERK_JWT_KEY`, en una sola línea. `CLERK_AUTHORIZED_PARTIES` queda en `http://localhost:5173`.
9. En el `.env`, `DEMO_CORREO_ESTUDIANTE` y `DEMO_CORREO_DOCENTE` (deben terminar en `@unac.edu.pe` y ser distintos:
   Clerk exige un correo por cuenta). Con un buzón propio, dos alias (`nombre+estudiante@unac.edu.pe`,
   `nombre+docente@unac.edu.pe`); sin buzón, direcciones `+clerk_test` (`demo+clerk_test@unac.edu.pe`), que en Test
   mode no reciben correo y su código de verificación es `424242`. Para entrar con Google, el correo de la cuenta debe
   ser el de esa cuenta de Google.
10. En el `.env`, `DEMO_PASSWORD`: 15 caracteres o más y que no sea una contraseña filtrada (Clerk la rechaza). Luego,
    `uv run python -m app.seed.clerk`.

Cada cuenta entra con Google o con su código y la contraseña: la alumna con `2415210318`, el docente con `100001`.

El comando se detiene sin tocar nada si falta `CLERK_SECRET_KEY`, un correo o `DEMO_PASSWORD`, o si un correo no es
`@unac.edu.pe`. Por cada cuenta imprime la persona, el correo, el `clerk_user_id` y si la creó o ya existía; la
contraseña no se imprime. Si Clerk la rechaza (p. ej., el correo ya es de otra cuenta), muestra el error y termina con
código 1.

### Dar de alta a alguien con rol

Sin CSV ni comandos: el rol se escribe en Clerk y la API crea el registro en el primer ingreso (`GET /api/v1/yo`). Es la
misma instancia de Clerk en local y en producción.

1. Con el paso 6 de arriba hecho: **Users → Create user** con un correo `@unac.edu.pe` (su correo debe quedar
   **verificado**; si no, la API responde `403`), **nombres y apellidos** (el apellido se parte en paterno y materno) y, para
   quien entre con correo y contraseña, la contraseña. Quien entra con Google usa ese mismo correo.
2. **Users → (la persona) → Metadata → Public**: `{"rol": "estudiante"}` o `{"rol": "docente"}` y guardar. Solo vale la
   metadata **pública** (solo se escribe desde el backend de Clerk); la `unsafe_metadata` nunca se lee. Si tu panel no
   muestra Metadata, usa la Backend API: `npx clerk@latest api users/<id>/metadata -X PATCH` con `{"public_metadata": {"rol": "docente"}}`.
3. La persona entra al front. La API, con el `sub` y los claims del token, crea en una sola transacción:
   - **Estudiante:** `persona`, `estudiante` (plan vigente con `vigente_desde` más reciente, hoy el 2026; sede Callao;
     `periodo_ingreso` = el **periodo según la fecha** (el que está en curso y, en vacaciones, el siguiente: así su primer
     ciclo es el 1); código
     `AA15210NNN` con `AA` el año de ese periodo y `NNN` desde `301`), su `usuario`, su `usuario_rol` y su **deuda de
     «Derecho de matrícula»** (S/ 120 del concepto, vence al cerrar el plazo de matrícula o, si ya pasó, en 7 días).
     **Sin matrícula**: ve el aviso
     de la deuda en el inicio, arma el borrador, y al pagarla (Stripe de prueba) puede completar la matrícula. Necesita
     ese periodo sembrado con su ciclo 1 (seed de producción o `app.seed.primer_ciclo`).
   - **Docente:** `persona`, `docente` (grado `Lic.`, el departamento de la estructura), `usuario` y `usuario_rol`. Sin
     secciones. El grado se corrige a mano en la base si hace falta.
   - Nombres: `nombres` o, si falta, la parte local del correo; `apellidos`, paterno = primera palabra y materno = el resto.
     Cada uno se recorta a 100 caracteres. El correo debe ser ASCII (un carácter como el signo Kelvin da `403`).
4. **Quitar el acceso:** borrar la clave `rol` de la metadata. En un minuto como máximo (el token se renueva cada 60 s) el
   acceso nuevo da `403`; el registro queda y vuelve a funcionar si se repone el rol.
5. **Cambiar de rol:** cambiar el valor da `403` (no coincide con el registro). Borra el registro con el SQL de §10
   («Borrar a un invitado») y el siguiente ingreso lo crea con el rol nuevo. Para cambiar de rol a una persona, solo el
   paso 3 de ese apartado (no borres su cuenta de Clerk). Nunca se tiene un rol viejo ni ambos.

Casos que dan `403` y no crean nada: sin `rol` válido (`estudiante` o `docente`), correo no verificado o fuera de
`@unac.edu.pe`, y **correo que ya es de una persona existente** (por ejemplo, un docente sembrado: no se vincula ni se
duplica; se resuelve a mano). Sin periodo de ingreso (ni uno en curso ni uno que empiece después de hoy, con su plazo) o sin el
concepto «Derecho de matrícula», el **estudiante** recibe `503` y no se crea nada; el docente entra igual. Las cuentas con `external_id` (las del seed y las de `app.seed.clerk`) siguen entrando sin `rol`; si lo traen, debe ser el de la base.

### Pagos con Stripe

«Pagar» abre la página de Stripe (Checkout, **modo prueba**, solo tarjeta, en soles) y la deuda se actualiza con el
aviso que Stripe manda al webhook. Solo hace falta para pagar: el resto de la API funciona sin claves.

| Variable (`.env`) | De dónde sale |
|---|---|
| `STRIPE_SECRET_KEY` | Dashboard de Stripe en modo prueba › Developers › API keys › Secret key (`sk_test_…`) |
| `STRIPE_WEBHOOK_SECRET` | `stripe listen --print-secret` (`whsec_…`) |
| `PAGOS_URL_RETORNO` | opcional; solo si el front no está en `http://localhost:5173` |

La tarjeta debe estar activada en los métodos de pago del sandbox (Dashboard › Settings › Payment methods); si no,
«Pagar» responde `502`.

No hace falta la clave publicable. Las claves no van a git ni al chat. Con una clave que no empiece con `sk_test_` o
`rk_test_` (o si falta alguna de las dos), «Pagar» y el webhook responden `503`: una clave real nunca se usa.

1. `stripe login` en la **misma cuenta** (sandbox del SGA) de la que salió la clave secreta.
2. Con la API en `:8000`, dejar abierto:
   `stripe listen --events checkout.session.completed --forward-to localhost:8000/api/v1/pagos/webhook`
3. Pagar con `4242 4242 4242 4242`, fecha futura y cualquier CVC. Rechazo: `4000 0000 0000 0002`.
4. Si el listener estaba apagado al pagar: `stripe events resend evt_…` (el id está en el Dashboard).
5. Si cambias de cuenta de Stripe, vuelve a sembrar (los ids guardados son de la anterior).

En una base que ya existía, una vez: `uv run alembic upgrade head`, `uv run python -m app.seed` (la **vacía**),
`uv run python -m app.seed.clerk` y `uv run python -m app.seed.cloudinary`. Sin volver a sembrar nadie debe nada.

### Ver el caso con deuda

Alejandra (2415210318) arranca el seed debiendo el derecho de matrícula 2027A: está bloqueada para matricularse hasta
que lo pague. Con el seed deben 10 de 90 estudiantes (ella y uno de cada diez, p. ej. María José Chávez, 2415210309),
pero solo Alejandra y el Dr. Villanueva tienen cuenta de Clerk.

Para devolverle la deuda después de pagar, sin volver a sembrar, en la base `sga`:

```bash
docker compose exec db psql -U sga -d sga \
  -c "DELETE FROM pago WHERE deuda_id = (SELECT id FROM deuda WHERE codigo_pago = '2415210318-27A-0001')" \
  -c "UPDATE deuda SET stripe_checkout_session_id = NULL WHERE codigo_pago = '2415210318-27A-0001'"
```

Ese SQL devuelve la deuda, pero la matrícula que ya se completó sigue completada: para repetir la demo entera
(bloqueada → paga → matricula) hay que volver a sembrar.

### Probar el seed sin tocar el demo

El seed de producción (`app.seed.produccion`) deja la base como si se usara de verdad: estructura, un periodo en curso
que empieza en `--inicio` (un lunes; `2026B` si cae de julio a diciembre, `2026A` si no), 4 docentes (`100001` a
`100004`), 7 cursos del ciclo 1 (plan 2026) con su horario sin cruces y 70 estudiantes ficticios (`2615210101` a
`2615210170`, 10 distintos por curso, cada uno en un solo curso). No crea notas, asistencia, actas ni deudas, y no
vacía nada: si la base ya tiene personas o periodos, se niega. `--inicio` no puede ser un periodo ya terminado.

Solo variables de modo local: `DATABASE_URL` y `ENTORNO=produccion` (solo para esta terminal), `DEMO_PASSWORD`,
`CLERK_SECRET_KEY` y `CLOUDINARY_*` del `.env` actual. Sin `FECHA_DEMO` al correr el comando (el paso 2 dice cómo): con la
del demo puesta, «hoy» sería esa fecha y el seed se negaría con un `--inicio` posterior. Con `ENTORNO=produccion`, un
`uv run python -m app.seed` olvidado en esa terminal se niega en vez de vaciar `sga_prod`.

1. Crear la base, una vez: `docker compose exec db createdb -U sga sga_prod`.
2. Apuntar esa terminal a ella (la variable de entorno pisa a `.env`), marcarla como producción y quitar la fecha del
   demo. La URL es la de tu `.env` cambiando solo el nombre de la base a `sga_prod`; con la de `.env.example`:
   `export DATABASE_URL="postgresql+asyncpg://sga:sga@localhost:5432/sga_prod" ENTORNO=produccion`.
   Para la fecha, comenta o borra la línea `FECHA_DEMO` del `.env` (acuérdate de restaurarla para volver al demo), o
   exporta `export FECHA_DEMO=<la fecha de hoy, AAAA-MM-DD>`. Exportarla vacía **no** sirve: una variable vacía se
   ignora y gana el valor del `.env`.
3. Migrar: `uv run alembic upgrade head` (`migrations/env.py` lee `settings.database_url`).
4. Sembrar: `uv run python -m app.seed.produccion --inicio AAAA-MM-DD [--docentes]`; luego `python -m app.seed.reales <csv>`.
5. Volver al demo: `unset DATABASE_URL ENTORNO FECHA_DEMO` (o cerrar esa terminal) y, si la comentaste, restaura la línea
   `FECHA_DEMO` del `.env`: el demo la necesita. Sin las variables, todo apunta otra vez a `sga` y `ENTORNO` vuelve a
   `desarrollo`.

Opcional, con la misma `DATABASE_URL`: `uv run python -m app.seed.clerk --docentes` (si no se pasó `--docentes` al
sembrar, o para reintentar si Clerk falló a medias) y `uv run python -m app.seed.cloudinary --todas` (sílabos
genéricos; el material de ejemplo lo sube el docente).

**Estudiantes reales.** Antes de poner a alguien en el CSV se le pide permiso (regla de datos, §10). El CSV vive
**fuera de git** (el `.gitignore` ignora todo `*.csv`; nunca lo agregues a la fuerza) y trae
`correo,nombres,apellido_paterno,apellido_materno`, con correos `@unac.edu.pe`. Por cada fila crea la
persona, el estudiante (código desde `2615210201`), su matrícula en las 7 secciones y la deuda «Derecho de matrícula»
(el cupo de 22 deja 10 ficticios + hasta 12 reales por sección); después crea su usuario en Clerk, sin contraseña:
entra con el código que le llega al correo. Se puede repetir (lo que ya existe se salta). Se detiene sin tocar nada
si una fila es inválida, si el correo no es `@unac.edu.pe`, si es el de un ficticio o si el cupo se llena.
Necesita el seed de producción corrido y un periodo en curso (`--inicio` de hoy o antes).

**Clerk compartido.** Se usa el Clerk de desarrollo actual, el mismo del demo. Las cuentas se buscan por `external_id`
(= `persona.id`) y los ids de ambas bases pueden coincidir. Por eso nunca se toca una cuenta que ya exista con ese
`external_id` y otro correo (el de la persona de esa base; en las cuentas de demo, `DEMO_CORREO_*`): con `--docentes` (y
con `app.seed.clerk`) se salta con un `AVISO` y, al final, se dice cuántas se saltaron; los reales se detienen sin tocar
esa cuenta (bórrala en Clerk o revisa el orden del CSV; los anteriores del CSV ya quedaron). El caso conocido es el Dr.
Villanueva: es la persona 1 en `sga` y en `sga_prod`, pero su cuenta de demo usa `DEMO_CORREO_DOCENTE` y el docente de
producción `jvillanueva@unac.edu.pe`, así que `--docentes` salta a `100001`, que no queda con `usuario` en `sga_prod`
(entrar con esa cuenta da `403`). Para probar docentes en producción, usa `100002` a `100004`. Sin `--docentes` ni
reales no se toca Clerk.

**Instancia de Clerk de producción (futuro, sin construir).** Cuando haya servidor y dominio: una instancia aparte
(sin Test mode) con **Invite-only**, los claims de sesión del paso 6 (Sessions › Customize session token), username opcional y solo numérico, Google con credenciales propias (en producción Clerk no presta las
suyas) y su propia Secret key y PEM en las variables del servidor, con `ENTORNO=produccion`. Reconfirmar en Clerk sus
límites de peticiones, que difieren de los de desarrollo.

### Sembrar el primer ciclo del siguiente periodo

El estudiante que da de alta la API ingresa en el **periodo en curso** (en vacaciones, en el siguiente) y necesita sus
secciones de ciclo 1. Como un periodo ya empezado no se puede sembrar, cada uno se siembra antes de que termine el
anterior. Cambia solo el calendario y la oferta; no vacía nada ni toca Clerk, Stripe ni migraciones.

`uv run python -m app.seed.primer_ciclo --inicio AAAA-MM-DD [--turnos N]`: `--inicio` es el lunes de la semana 1 (el
2027A: `2027-03-29`; la matrícula va del 15 al 26 de marzo) y `--turnos` (por defecto 1) crea N juegos de las 7 secciones
(`01S`, `02S`…), cada turno sin cruces propios y con **22 plazas por sección**: con `--turnos 2` caben 44 estudiantes.
Usa los docentes del periodo más reciente y el plan vigente más reciente. Si el periodo ya tiene esas secciones, dice
«ya está» y no cambia nada; se niega, sin escribir, si `--inicio` no es lunes ni posterior a hoy (`hoy()` respeta
`FECHA_DEMO`), si `--turnos` es menor que 1, si los turnos no caben (con el seed de producción, 8 como máximo: se agotan
docentes y aulas) o si el periodo ya existe con otro inicio. Los turnos no se cruzan entre sí; si el periodo ya existía
con otras secciones, también esquivan los docentes y aulas de sus horarios. Los borradores abandonados ocupan plaza;
sin cupo, guardar el borrador da `409`.

**Cuándo sembrar.** 2027B (`--inicio 2027-08-23`) antes del 17-07-2027, cuando termina 2027A (si ya está, el comando
dice «ya está»); 2028A, antes del 11-12-2027, cuando termina 2027B. Y así con cada periodo siguiente: si falta, en
vacaciones el alta da `503`.

**Pasos del director.** Con `DATABASE_URL` tomada de `~/.sga-neon` y escrita solo en la terminal, nunca en el `.env`:

```bash
read -rs DATABASE_URL && export DATABASE_URL    # pegar la cadena de Neon; no se ve ni queda en el historial
export ENTORNO=produccion FECHA_DEMO=$(TZ=America/Lima date +%F)
uv run python -m app.seed.primer_ciclo --inicio 2027-08-23 --turnos 2
unset DATABASE_URL ENTORNO FECHA_DEMO
```

`primer_ciclo` no mira `ENTORNO`: `ENTORNO=produccion` es solo costumbre y seguridad de otros comandos de esa terminal.
`FECHA_DEMO` sí cuenta: fija el «hoy» de la validación `--inicio` posterior a hoy.

Nunca `python -m app.seed` ni `pytest` en esa terminal. Después, con una cuenta nueva de Clerk con `{"rol": "estudiante"}`:
inicio con el aviso de la deuda, «Deudas y pagos» con S/ 120.00, Matrícula con 7 cursos y la regla «Deudas» en rojo; «Pagar»
con `4242 4242 4242 4242` → «Confirmando…» → desbloqueo sin recargar → «Matricular».

### Alumnos avanzados

Para dar más historial a los compañeros que ya tienen cuenta: `uv run python -m app.seed.avanzados <csv>` los pasa de
ciclo 1 a **ciclo 5** (ingreso 2024B, plan 2023). No vacía nada, no toca Clerk, Stripe ni Cloudinary y no crea personas:
cada una debe haber entrado antes (así la API le creó su `usuario`). Su código no cambia.

El CSV vive **fuera de git** (`*.csv` ignorado) y trae una columna `correo` (las demás se ignoran): de 1 a 4 filas, correos
`@unac.edu.pe` sin repetir. El orden fija el nivel de cada uno (17, 15, 13 y 12 de nota media): niveles distintos dan
puestos distintos en el orden de mérito.

Por alumno deja: 4 periodos aprobados (2024B a 2026A, ciclos 1 a 4; 26 cursos, sin `ISEE304` ni `ISEE406`, con notas ≥ 11
y su deuda de matrícula pagada sin Stripe), la matrícula de ciclo 5 en 2026B (`ISEE501` a `505`, sin notas ni asistencia) y
la deuda de 2026B pagada. **Destruye** la matrícula 2026B de ciclo 1 (detalle, grupos, notas sueltas, asistencia y
constancia); conserva su `completada_en` y su deuda y pago de 2026B (si falta o está pendiente, la deja pagada con un pago
simulado). Crea (o reutiliza, si una corrida previa ya los dejó) los 4 periodos pasados y una sección `01S` por curso
(31 en total, con docentes que tengan `usuario`, sin cruces). Se puede repetir: quien ya es avanzado se salta; un 4.º
alumno más tarde reutiliza la estructura. Se niega, sin escribir, si una fila no existe, no tiene `usuario` o no está en
ciclo 1, si hay más de 4 filas, si el periodo en curso no es 2026B, si ningún docente tiene `usuario`, o si la
estructura de los periodos pasados quedó incompleta.

La salida solo trae conteos (`4 convertidos, 0 ya estaban; +31 secciones.`); los errores dicen «Fila N», nunca un correo,
nombre o código.

**Pasos del director.** Con `DATABASE_URL` tomada de `~/.sga-neon` y escrita solo en la terminal; la salida no se pega en
chats ni PRs:

1. Permiso de cada compañero (casilla de Aprobación del spec).
2. Que cada uno haya entrado una vez. Quien fue borrado de Neon y vuelve a entrar nace de nuevo como ciclo 1.
3. `avanzados.csv` fuera del repo, con la columna `correo`.
4. ```bash
   read -rs DATABASE_URL && export DATABASE_URL
   export ENTORNO=produccion FECHA_DEMO=$(TZ=America/Lima date +%F)
   uv run python -m app.seed.avanzados ~/privado/avanzados.csv
   uv run python -m app.seed.cloudinary --todas        # sílabos de las 5 secciones nuevas de 2026B
   unset DATABASE_URL ENTORNO FECHA_DEMO
   ```
   `cloudinary --todas` cubre las secciones del periodo en curso, así que incluye las 5 nuevas.
5. Cada uno entra como siempre (código a su correo). **Al terminar o si lo piden:** `uv run python -m app.seed.avanzados
   --borrar <csv>` borra a la persona completa (matrículas, notas, marcas, constancias, deudas, pagos, `usuario`,
   estudiante y persona; las secciones y periodos creados quedan) y dice cuántas tenían cliente en Stripe; después, a mano,
   su usuario en Clerk, su cliente en Stripe y el sílabo en Cloudinary si aplica.

Nunca `python -m app.seed` ni `pytest` en esa terminal. Las pruebas (`tests/seed/test_avanzados.py`) usan correos
ficticios en un CSV temporal y `sga_test`.

## 8. Pruebas

- Un test mínimo por comportamiento nuevo: el más pequeño que falla si la lógica se rompe.
- `httpx.AsyncClient` con `ASGITransport(app=app)` y `@pytest.mark.anyio`, contra PostgreSQL real.
- La autenticación se reemplaza en pruebas con `app.dependency_overrides`.
- pytest importa con `--import-mode=importlib` (`pyproject.toml`): dos carpetas pueden tener un `test_service.py`.
- pytest usa la base de `DATABASE_URL` con `_test` al final del nombre (`sga` → `sga_test`): `tests/conftest.py` cambia
  la URL antes de importar `app.core.db`, fija `FECHA_DEMO` en 2026-12-03 y migra a `head`. Si el engine no apunta a una
  base `_test`, pytest se detiene sin tocar nada. Las pruebas del seed lo corren por su cuenta, porque vacía toda la base.

```python
# tests/modules/programacion/test_router.py
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app

@pytest.mark.anyio
async def test_mi_horario_sin_token_responde_401():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        r = await ac.get("/api/v1/horarios/mio")
    assert r.status_code == 401
```

## 9. Ramas, commits y CI

- `main` = producción y rama por defecto; `develop` = integración, protegida (PR con CI verde y rama al día). Cada cambio en `feature/<tema>` desde `develop`, PR a `develop`; a `main` solo `develop`.
- Commits con Conventional Commits en español: `feat: agrega endpoint de horario`.
- CI (GitHub Actions): el workflow está en `.github/workflows/ci.yml`; en cada PR instala las librerías del sistema de WeasyPrint (`libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core`) y corre ruff (check y format --check), pyright, lint-imports, la migración arriba, abajo y arriba más `alembic check`, y pytest con un PostgreSQL de servicio cuya base se llama `sga_test` (`POSTGRES_DB` y `DATABASE_URL`).
- El flujo de trabajo con agentes (spec → developer → reviewer) está en `CLAUDE.md` de la carpeta `Proyecto-SGA`.

## 10. Despliegue

Demo en línea: front `sga-intranet` en **Vercel**, API `sga-api` en **Render** (plan gratuito) y base en **Neon**
(proyecto «SGA-PW-us», rama `main`, `aws-us-east-1`, PostgreSQL 18), ya migrada y sembrada con
`app.seed.produccion`. Stripe en modo prueba, Clerk de desarrollo (la misma aplicación que en local) y sin dominio
propio. El proyecto Neon anterior («SGA-PW») queda sin usar.

**Datos.** Docentes y estudiantes del seed: ficticios. Los estudiantes que el director invita son **reales**: antes de
ponerlos en el CSV se les pide permiso (avisando que es una demo), sus datos nunca entran a git, logs, PRs ni capturas,
y se borran **en Neon, Clerk y Stripe** al terminar o si lo piden (ver «Borrar a un invitado»). A Cloudinary el
estudiante no sube nada (el material lo sube el docente): no queda nada suyo allí.

Los pasos van en orden y se hacen en los paneles. No pegar valores en git ni en el chat.

### A. Publicar el código

PR `develop` → `main` en cada repo, con **merge commit** (no squash). Render y Vercel despliegan solo `main`. Conviene
proteger `main` en ambos (solo PR con CI).

### B. Render

Antes, en Neon › Connect: proyecto «SGA-PW-us», rama `main`, «Connection pooling» apagado. La cadena queda
`postgresql+asyncpg://USUARIO:CLAVE@HOST/BASE?ssl=require` (host sin `-pooler`; ver «Base en Neon», §6).

Luego: New › Blueprint › `sga-backend`, rama `main`. [`render.yaml`](../render.yaml) crea el servicio y el panel pide:

| Variables | Valor |
|---|---|
| `DATABASE_URL` | la cadena de arriba |
| `CLERK_JWT_KEY` | la PEM completa (Clerk › API keys); si el formulario no admite saltos de línea, editarla luego en Environment |
| `CLERK_AUTHORIZED_PARTIES`, `CORS_ORIGINS` | `https://sga-intranet.vercel.app`, sin `/` final |
| `PAGOS_URL_RETORNO` | `https://sga-intranet.vercel.app/deudas` |
| `VERIFICAR_URL_BASE` | `https://sga-intranet.vercel.app/verificar` |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | los del `.env` local |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | `sk_test_…`; el `whsec_…` sale en D (primero, cualquier texto) |

`https://sga-intranet.vercel.app` es la URL prevista del front: Vercel la deriva del nombre del proyecto (`sga-intranet`)
y, si está ocupado, agrega un sufijo. Es la URL prevista; se confirma en C paso 5 (SETUP del front) y, si cambió, se
corrigen las cuatro variables y se redespliega.

`ENTORNO=produccion` ya va en el Blueprint. **No** crear `CLERK_SECRET_KEY`, `DEMO_*`, `FECHA_DEMO` ni `PORT`. Anotar
la URL que Render muestre para el servicio (`https://….onrender.com`; el nombre exacto lo asigna Render): se usa en C y D.
El panel solo pide estos valores al crear el Blueprint: después se cambian en Environment (una variable nueva en
`render.yaml` hay que añadirla a mano).

El contenedor corre `alembic upgrade head` antes de servir; si una migración falla, queda la versión anterior.

### C. Vercel

Add New › Project › `sga-frontend`, nombre `sga-intranet`, preset Vite. Variables de **Production**: `VITE_API_URL` (la
URL de Render anotada en B, sin `/` final), `VITE_CLERK_PUBLISHABLE_KEY` (`pk_test_…`) y `ENABLE_EXPERIMENTAL_COREPACK` = `1`.
Settings › Build and Deployment › Node.js **24.x** y volver a desplegar. Luego **confirmar la URL del front**
(Settings › Domains): si no es `https://sga-intranet.vercel.app`, corregir en Render `CLERK_AUTHORIZED_PARTIES`,
`CORS_ORIGINS`, `PAGOS_URL_RETORNO` y `VERIFICAR_URL_BASE`, y redesplegar. Cambiar una `VITE_*` exige redesplegar.
Detalle (paso 5 incluido) en el SETUP del
[front](https://github.com/leandro291/sga-frontend/blob/develop/docs/SETUP.md).

### D. Stripe

En el mismo sandbox de la clave: Webhooks › Create an event destination › Your account › payload **Snapshot** (no
«Thin», que sale recomendado) › evento `checkout.session.completed` › Webhook endpoint ›
`https://….onrender.com/api/v1/pagos/webhook`. Copiar su `whsec_…` (no es el de `stripe listen`) a
`STRIPE_WEBHOOK_SECRET` en Render y redesplegar.

### E. Cuentas

Desde la máquina del director, con `CLERK_SECRET_KEY` y `DEMO_PASSWORD` en el `.env`. La base y los sílabos ya están.
**Nunca `python -m app.seed` contra Neon** ni `pytest` en esta terminal. La `DATABASE_URL` va solo en la terminal, no en
el `.env`; `FECHA_DEMO` no debe valer la del demo (§7, «Probar el seed sin tocar el demo»).

```bash
read -rs DATABASE_URL && export DATABASE_URL    # pegar la cadena de B: no se ve ni queda en el historial
export ENTORNO=produccion FECHA_DEMO=$(TZ=America/Lima date +%F)
uv run python -m app.seed.clerk --docentes      # se puede repetir
uv run python -m app.seed.reales <csv>          # CSV fuera de git (§7, «Estudiantes reales»)
unset DATABASE_URL ENTORNO FECHA_DEMO
```

`100001` se salta porque es la cuenta del demo local (§7, «Clerk compartido»). Los correos de los invitados no deben
estar ya en otra cuenta de Clerk (p. ej. `DEMO_CORREO_*`). La salida de estos comandos no se pega en el chat, PRs ni
issues: los errores muestran correos.

### F. Clerk

En Users, activar **Bypass Device Trust** en las cuentas de docentes que se vayan a enseñar: sus correos son ficticios y
no reciben el código. Los reales entran con el código que llega a su correo.

### Verificación

1. `https://….onrender.com/api/v1/salud` → `200` con `base_datos: "ok"`; el log de Render muestra Alembic y el puerto
   10000.
2. Log de Vercel: Node 24 y pnpm 12. Abrir `/horario` directo y recargar: sin 404.
3. En ventana privada, entrar como `100002`: carga el inicio, sin errores de CORS ni `401` en la consola.
4. Entrar como el estudiante de demo (real): «Mi horario», matrícula y constancia en PDF; el QR abre
   `/verificar/{código}`.
5. Docente: descargar un sílabo (Cloudinary).
6. Con ese estudiante, «Pagar» el derecho de matrícula con `4242 4242 4242 4242`: vuelve a `/deudas`, queda pagada y
   Stripe marca el evento `200`.
7. Tras 20 min sin uso, abrir la app: responde en alrededor de 1 min.

No guardar en git ni en PRs capturas o logs con datos del estudiante real.

### Límites de la demo

- Render duerme a los 15 min sin tráfico y tarda ~1 min en despertar; Neon, a los 5 min. Si el aviso de Stripe llega
  con la API dormida, en sandbox reintenta 3 veces en unas horas; también se puede usar «Resend».
- El Clerk es el mismo que en local: `app.seed.clerk` en local puede cambiar la contraseña de una cuenta en línea con el
  mismo `external_id` y correo. Límite: 100 usuarios.
- Cuotas gratuitas: Neon, 100 CU-horas al mes; Render, 750 horas.

**Volver atrás:** redesplegar la versión anterior en Render o Vercel. Las migraciones no se deshacen solas.

### Borrar a un invitado

A mano (no hay comando), al terminar la demo, si lo pide o para cambiar de rol a quien dio de alta la API
(el registro que crea la API nace con la deuda del derecho de matrícula, y este SQL borra la deuda y su pago; solo
tiene cliente de Stripe si pulsó «Pagar»).
**Para cambiar de rol a una persona, solo el paso 3 (no borres su cuenta de Clerk).**

1. Clerk › Users: borrar su cuenta.
2. Stripe (sandbox) › Customers: borrar el cliente con su correo (solo si pagó o pulsó «Pagar»; `app/core/pasarela.py`
   lo crea con su correo y nombre). Borrar el cliente quita sus tarjetas. Límite conocido: no está confirmado que los
   PaymentIntents o las sesiones de Checkout de prueba conserven el correo, ni que borrar el cliente los limpie;
   revisar en el Dashboard (Payments) que no muestren su correo.
3. Neon › SQL Editor (proyecto «SGA-PW-us», rama `main`): correr esto con su correo, en minúsculas. Es una sola
   transacción; no guardar la consulta con el correo y borrar la entrada del historial del editor. **Estudiante:**

   ```sql
   DO $$
   DECLARE
     p int := (SELECT persona_id FROM estudiante JOIN persona ON persona.id = persona_id
               WHERE correo = 'CORREO@unac.edu.pe');
     m int[] := ARRAY(SELECT id FROM matricula WHERE estudiante_id = p);
     d int[] := ARRAY(SELECT id FROM detalle_matricula WHERE matricula_id = ANY(m));
   BEGIN
     IF p IS NULL THEN RAISE EXCEPTION 'No hay un estudiante con ese correo'; END IF;
     DELETE FROM asistencia WHERE detalle_id = ANY(d);
     DELETE FROM calificacion WHERE detalle_id = ANY(d);
     DELETE FROM detalle_matricula_grupo WHERE detalle_id = ANY(d);
     DELETE FROM detalle_matricula WHERE id = ANY(d);
     DELETE FROM documento WHERE matricula_id = ANY(m);
     DELETE FROM matricula WHERE id = ANY(m);
     DELETE FROM pago WHERE deuda_id IN (SELECT id FROM deuda WHERE persona_id = p);
     DELETE FROM deuda WHERE persona_id = p;
     DELETE FROM usuario_rol WHERE usuario_id IN (SELECT id FROM usuario WHERE persona_id = p);
     DELETE FROM usuario WHERE persona_id = p;
     DELETE FROM estudiante WHERE persona_id = p;
     DELETE FROM persona WHERE id = p;
   END $$;
   ```

   **Docente** (mismo cuidado; un docente sin secciones, como el que crea la API):

   ```sql
   DO $$
   DECLARE
     p int := (SELECT persona_id FROM docente JOIN persona ON persona.id = persona_id
               WHERE correo = 'CORREO@unac.edu.pe');
   BEGIN
     IF p IS NULL THEN RAISE EXCEPTION 'No hay un docente con ese correo'; END IF;
     DELETE FROM usuario_rol WHERE usuario_id IN (SELECT id FROM usuario WHERE persona_id = p);
     DELETE FROM usuario WHERE persona_id = p;
     DELETE FROM docente WHERE persona_id = p;
     DELETE FROM persona WHERE id = p;
   END $$;
   ```

   No sirve si el docente tiene secciones o actas cerradas (FK, p. ej. `acta.cerrada_por`,
   `fk_acta_cerrada_por_usuario`): la base rechaza el borrado y no cambia nada.

4. Si venía del CSV de reales, quitar su fila (o `app.seed.reales` lo vuelve a crear).

La auditoría queda: solo guarda ids y estados.

### Pasar a la matrícula según la fecha (director, una vez)

En este orden y **sin vaciar nada**. Los borrados en Neon son del director y el de las cuentas se confirma antes.
Que nadie entre por primera vez hasta terminar el paso 4: entre publicar y borrar las actas caería en secciones con acta cerrada.

1. Publicar back y front en `main`.
2. Render › `sga-api` › Environment: **borrar `FECHA_DEMO`** y redesplegar. Antes de tocar las actas: con la fecha puesta,
   la API las vuelve a cerrar al arrancar. En local, `FECHA_DEMO` se queda.
3. Neon › SQL Editor (proyecto «SGA-PW-us», rama `main`). Debe contar **7**:

   ```sql
   SELECT count(*) FROM acta a JOIN seccion s ON s.id = a.seccion_id JOIN periodo p ON p.id = s.periodo_id
   WHERE p.codigo = '2026B' AND a.cerrada_por IS NULL;
   ```

   Borrar actas y auditoría en una sola sentencia (debe afectar **7** filas):

   ```sql
   WITH borradas AS (
     DELETE FROM acta a USING seccion s, periodo p
     WHERE a.seccion_id = s.id AND s.periodo_id = p.id AND p.codigo = '2026B' AND a.cerrada_por IS NULL
     RETURNING a.seccion_id)
   DELETE FROM auditoria WHERE tabla = 'acta' AND accion = 'crear' AND usuario_id IS NULL
     AND registro_id IN (SELECT seccion_id FROM borradas);
   ```

   Comprobar que no quedó nada hecho con la fecha falsa (esperado: **0, 0, 0**; si no, avisar antes de seguir):

   ```sql
   SELECT (SELECT count(*) FROM evaluacion WHERE publicada_en IS NOT NULL),
          (SELECT count(*) FROM calificacion), (SELECT count(*) FROM asistencia);
   ```

4. Las dos cuentas de prueba con registro: «Borrar a un invitado», **solo el paso 3** (el SQL; la cuenta de Clerk se
   queda) y, si pulsaron «Pagar», su cliente de Stripe de prueba. Vuelven a entrar y nacen en 2026B. Si alguna es de una
   persona real, pedirle permiso antes; si se deja, la matriculada en 2027A no verá cursos hasta el 29-03-2027.
5. La cuenta de Clerk sin registro no necesita nada: entrar. Verificar con ella: inicio con el aviso de la deuda,
   Matrícula 2026B con 7 cursos, pagar con `4242 4242 4242 4242`, matricular y ver «Mis Cursos».
