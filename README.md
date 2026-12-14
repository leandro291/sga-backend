# SGA · Intranet académica (backend)

API de una intranet universitaria para estudiantes y docentes: matrícula, deudas y pagos, horarios, notas,
asistencia, plan académico, orden de mérito, material de clase y constancias. Es un proyecto académico.

- **App publicada:** https://sga-frontend-silk.vercel.app
- **Interfaz:** [sga-frontend](https://github.com/leandro291/sga-frontend), con [capturas de las pantallas](https://github.com/leandro291/sga-frontend#capturas).

## Arquitectura

```mermaid
flowchart LR
    U([Estudiante o docente]) --> F["Frontend<br/>React + Vite · Vercel"]
    F -- "REST /api/v1 + token" --> A["API<br/>FastAPI · Render"]
    A --> DB[("PostgreSQL · Neon")]
    F -- "inicio de sesión" --> C[Clerk]
    A -. "verifica el token sin red" .- C
    A -- "crea la página de pago" --> S["Stripe<br/>modo prueba"]
    S -- "webhook firmado" --> A
    A -- "sube archivos y firma sus URL" --> CL[Cloudinary]
```

La API no guarda contraseñas: Clerk autentica y la API decide qué puede hacer cada persona según su rol en la base.

## Capas y módulos

Las dependencias van solo hacia abajo, y `import-linter` lo comprueba en CI:

```
app.main | app.seed  →  app.api  →  app.modules  →  app.core
```

| Capa | Qué contiene |
|---|---|
| `app/api` | rutas, permisos por rol y unión de módulos que no se importan entre sí |
| `app/modules` | reglas de negocio y modelos, por dominio |
| `app/core` | configuración, base de datos, fecha, Clerk, Stripe, Cloudinary y Excel |
| `app/seed` | datos de demo (ficticios) y altas |

Módulos, de arriba abajo (cada uno solo importa de los de abajo; `evaluacion` y `asistencia` no se importan entre sí):

| Módulo | Responsabilidad |
|---|---|
| `constancias` | PDF de constancia (con QR) y de reconocimiento; verificación |
| `evaluacion` | fórmula, notas, actas, calificaciones, mérito y avance del plan |
| `asistencia` | sesiones, marcas, porcentaje e inhabilitación |
| `matricula` | estudiantes, matrícula, validaciones y cursos |
| `pagos` | deudas y pagos |
| `programacion` | periodos, secciones, horarios, calendario y material |
| `planes_estudio` | planes, cursos, prerrequisitos y equivalencias |
| `identidad` | personas, docentes, usuarios y roles |
| `estructura_academica` | organizaciones, sedes y carreras |
| `auditoria` | registro de acciones sensibles |

## Reglas de negocio principales

- **Matrícula:** exige los prerrequisitos aprobados y los correquisitos, máximo de créditos del periodo (22 en el
  seed), cupo por sección y grupo, sin cruces de horario y sin deudas. Una vez completada no se cambia.
- **Matrícula congelada:** mientras la del periodo en curso no se cierra (vence la Unidad 4), no se puede armar la siguiente.
- **Deuda:** al estudiante nuevo se le emite el derecho de matrícula de **S/ 120**. Deuda pagada es la que tiene un
  pago exitoso, y ese pago lo registra únicamente el webhook firmado de Stripe.
- **Notas:** de 0 a 20; se aprueba con 11. El alumno ve cada nota en cuanto el docente la guarda.
- **Edición de notas:** solo la unidad vigente según el calendario. Al vencer, lo que falta cuenta 0.
- **Promedio:** `Σ(peso × nota) / Σ(peso de todas las evaluaciones del curso)`, entero con la mitad hacia arriba
  (10,5 es 11). Lo que todavía no tiene nota cuenta 0.
- **Actas:** se cierran solas al vencer la Unidad 4; después las notas no se cambian.
- **Inasistencia:** se inhabilita al llegar al 30 % de las sesiones programadas; las justificadas y las tardanzas no cuentan.
- **Mérito:** promedio ponderado por créditos, por periodo y ciclo, solo con periodos cerrados; reconocimiento para los puestos 1 a 3.
- **Roles:** en esta versión una persona es estudiante o docente, nunca ambos. Cada estudiante ve lo suyo; cada docente, sus secciones.

Detalle y casos borde: [docs/SYSTEM-DESIGN.md](docs/SYSTEM-DESIGN.md).

## API

Base `/api/v1`. Con el backend encendido, la documentación interactiva está en `http://localhost:8000/docs`.
Salvo donde se indica, cada ruta pide el token de Clerk (`Authorization: Bearer`) y el rol.

**Generales**

| Método y ruta | Qué hace |
|---|---|
| `GET /salud` | estado de la API y de la base (pública) |
| `GET /yo` | persona y roles; en el primer ingreso la registra |
| `GET /verificar/{codigo}` | verifica un documento por su QR (pública) |
| `POST /pagos/webhook` | aviso de Stripe (sin sesión, con firma) |

**Estudiante**

| Método y ruta | Qué hace |
|---|---|
| `GET /estudiante/inicio` | portada: clases de hoy, matrícula y deuda |
| `GET` · `PUT /matricula` | ver la matrícula y guardar el borrador |
| `POST /matricula/completar` | matricular |
| `GET /matricula/{periodo}/constancia` | constancia en PDF |
| `GET /estudiante/deuda` · `POST /estudiante/deudas/{deuda_id}/pagar` | estado de cuenta y página de pago |
| `GET /estudiante/cursos` · `GET /estudiante/horario/excel` | cursos con su horario; horario en Excel |
| `GET /estudiante/material` | sílabo y material |
| `GET /estudiante/calificaciones` · `GET /estudiante/asistencia` | notas y asistencia |
| `GET /estudiante/plan-academico` · `GET /estudiante/planes/{plan_id}` | avance del plan y cursos de otro plan |
| `GET /estudiante/merito` · `GET /estudiante/merito/{periodo}/reconocimiento` | orden de mérito y reconocimiento en PDF |

**Docente**

| Método y ruta | Qué hace |
|---|---|
| `GET /docente/inicio` · `GET /docente/secciones` | portada y secciones del periodo |
| `GET /secciones/{id}/alumnos` | alumnos con notas y asistencia |
| `GET` · `PUT /secciones/{id}/formula` | fórmula de calificación |
| `GET` · `PUT /secciones/{id}/notas` · `GET .../notas/excel` | registro de notas y su Excel |
| `GET /secciones/{id}/sesiones` · `GET` · `PUT .../sesiones/{horario_id}/{semana}` | asistencia por sesión |
| `GET /docente/material` · `POST /secciones/{id}/material` · `POST .../material/enlaces` | material, subir archivo o sílabo y agregar enlace |
| `PATCH` · `DELETE /material/{id}` | renombrar o quitar material |

## Stack

Python 3.13 · FastAPI · SQLAlchemy 2.1 asíncrono · PostgreSQL 18 · Alembic · WeasyPrint · openpyxl · uv · Ruff ·
pyright · pytest.

## Cómo correrlo

Necesitas uv, Docker y las librerías de WeasyPrint (en Debian o Ubuntu:
`sudo apt install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0`).

```bash
cp .env.example .env
uv sync
docker compose up -d                 # PostgreSQL local
uv run alembic upgrade head
uv run python -m app.seed            # VACÍA la base de DATABASE_URL y carga datos ficticios
uv run python -m app.seed.clerk      # crea y enlaza las cuentas de demo; repetir tras cada app.seed
uv run fastapi dev                   # http://localhost:8000/docs
```

Para iniciar sesión hace falta una aplicación propia de Clerk; Stripe (modo prueba) y Cloudinary solo se necesitan
para pagar y para subir material. Las variables están en [.env.example](.env.example) y los pasos en
[docs/SETUP.md](docs/SETUP.md). Ojo: si usas el mismo
Clerk que la app publicada, `app.seed.clerk` puede cambiar la contraseña de una cuenta en línea.

Calidad (lo que corre el CI, que además prueba subir y bajar las migraciones):

```bash
docker compose exec db createdb -U sga sga_test   # una sola vez
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run lint-imports && uv run pytest
uv run alembic check                              # modelos y migraciones coinciden
```

## Despliegue

| Pieza | Servicio |
|---|---|
| Frontend | Vercel |
| API | Render, con el [Dockerfile](Dockerfile) y el Blueprint [render.yaml](render.yaml) |
| Base de datos | Neon (PostgreSQL) |

Render y Vercel despliegan la rama `main`; el contenedor aplica las migraciones antes de servir. Las claves se
cargan en los paneles de cada servicio, nunca en git. Orden de los pasos: [docs/SETUP.md, «Despliegue»](docs/SETUP.md#10-despliegue).

## Documentación

- [docs/SYSTEM-DESIGN.md](docs/SYSTEM-DESIGN.md): requisitos, reglas y flujos.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): capas, módulos, sesión, PDF y archivos.
- [docs/MODELO-DATOS.md](docs/MODELO-DATOS.md): tablas y relaciones.
- [docs/SETUP.md](docs/SETUP.md): instalación, comandos y despliegue.
- [changelog/](changelog/): una entrada por PR.
