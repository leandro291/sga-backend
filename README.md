<img src="docs/logo.svg" alt="SGA" width="72" align="left">

# SGA · API

API REST de la intranet académica SGA, hecha con FastAPI, SQLAlchemy asíncrono y PostgreSQL. Aplica las reglas de la
universidad (matrícula, pagos, notas y asistencia), genera la constancia de matrícula en PDF con QR y sirve a la
[interfaz web](https://github.com/leandro291/sga-frontend).

**App publicada:** <https://sga.leandrorojas.tech> · **Interfaz:** [sga-frontend](https://github.com/leandro291/sga-frontend) · **Documentación:** [docs/](docs/)

<br clear="left">

Es un proyecto académico; las capturas y los ejemplos usan datos ficticios. La API corre en el plan gratuito de Render, así que la primera
petición tras un rato sin uso puede tardar cerca de un minuto.

Tiene 39 tablas, 10 módulos de negocio y más de 390 pruebas que corren contra PostgreSQL real.

## Arquitectura

![Arquitectura de SGA](docs/arquitectura.jpg)

La API no guarda contraseñas: Clerk autentica y la API decide qué puede hacer cada persona según su rol en la base. El
código está en cuatro capas y las dependencias solo van hacia abajo (`app.main` y `app.seed` → `app.api` →
`app.modules` → `app.core`); `import-linter` lo comprueba en cada pull request.

| Capa | Qué contiene |
|---|---|
| `app/api` | rutas, permisos por rol y unión de módulos que no se importan entre sí |
| `app/modules` | reglas de negocio y modelos, por dominio |
| `app/core` | configuración, base de datos, fecha, Clerk, Stripe, Cloudinary y Excel |
| `app/seed` | datos de demo (ficticios) y altas |

### Módulos

<details>
<summary><b>Los 10 módulos de negocio</b></summary>
<br>

De arriba abajo; cada uno solo importa de los de abajo (`evaluacion` y `asistencia` no se importan entre sí):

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

</details>

## Cómo se matricula

Mientras arma su borrador, la API no deja elegir una sección sin cupo. Al completar, revisa todo junto y, si algo no
cumple, responde con la lista de todos los motivos, no solo el primero. Si todo cuadra, la matrícula queda completada y
ya no se cambia.

```mermaid
flowchart LR
    A([Arma su borrador]) --> B["Elige secciones<br/>la API cuida el cupo"]
    B --> C{"Al completar revisa<br/>deudas · prerrequisitos y correquisitos<br/>máximo de créditos · cruces de horario"}
    C -- "algo falla" --> X[/"Responde con todos los motivos"/]
    X --> A
    C -- "todo cuadra" --> F([Matrícula completada])
    F --> G[[Constancia en PDF con QR]]
```

## Cómo se paga

La API nunca marca una deuda como pagada por su cuenta: el pago lo escribe solo el aviso firmado de Stripe.

```mermaid
sequenceDiagram
    autonumber
    actor E as Estudiante
    participant A as API de SGA
    participant S as Stripe (modo prueba)
    E->>A: Pagar mi deuda
    A->>S: Crea la página de pago con el monto de la base
    S-->>E: Página de pago
    E->>S: Paga con tarjeta
    S->>A: Aviso firmado (webhook)
    A->>A: Verifica la firma y registra el pago, una sola vez
    A-->>E: La deuda queda saldada y ya puede matricularse
```

## Documentos en PDF

La constancia de matrícula lleva un QR que abre una página pública de verificación, y el reconocimiento al mérito es
para los puestos 1 a 3. Estos salen de las plantillas reales del proyecto, con datos ficticios; la constancia está
recortada para que entren el QR y su leyenda.

![Constancia de matrícula y reconocimiento al mérito](docs/documentos.png)

## Pantallas que usan la API

Capturas de [sga-frontend](https://github.com/leandro291/sga-frontend), con los datos de demostración.

![Matrícula](docs/capturas/matricula.png)

![Calificaciones](docs/capturas/calificaciones.png)

![Registro de notas del docente](docs/capturas/registro-notas.png)

## Reglas de negocio

Lo que hace especial a esta API es que las reglas viven en un solo lugar y tienen pruebas:

| Tema | Regla |
|---|---|
| **Matrícula** | exige los prerrequisitos aprobados y los correquisitos, máximo de créditos del periodo (22 en el seed), cupo por sección y grupo, sin cruces de horario y sin deudas. Una vez completada no se cambia |
| **Matrícula congelada** | mientras la del periodo en curso no se cierra (vence la Unidad 4), no se puede armar la siguiente |
| **Deuda** | al estudiante nuevo se le emite el derecho de matrícula de **S/ 120**. Deuda pagada es la que tiene un pago exitoso, y ese pago lo registra únicamente el webhook firmado de Stripe |
| **Notas** | de 0 a 20; se aprueba con 11. El alumno ve cada nota en cuanto el docente la guarda |
| **Edición de notas** | solo la unidad vigente según el calendario. Al vencer, lo que falta cuenta 0 |
| **Promedio** | `Σ(peso × nota) / Σ(peso de todas las evaluaciones del curso)`, entero con la mitad hacia arriba (10,5 es 11). Lo que todavía no tiene nota cuenta 0 |
| **Actas** | se cierran solas al vencer la Unidad 4; después las notas no se cambian |
| **Inasistencia** | se inhabilita al llegar al 30 % de las sesiones programadas; las justificadas y las tardanzas no cuentan |
| **Mérito** | promedio ponderado por créditos, por periodo y ciclo, solo con periodos cerrados; reconocimiento para los puestos 1 a 3 |
| **Roles** | en esta versión una persona es estudiante o docente, nunca ambos. Cada estudiante ve lo suyo; cada docente, sus secciones |

Detalle y casos borde: [docs/SYSTEM-DESIGN.md](docs/SYSTEM-DESIGN.md).

## API

Base `/api/v1`. Con el backend encendido, la documentación interactiva (Swagger) está en
`http://localhost:8000/docs`. Salvo donde se indica, cada ruta pide el token de Clerk (`Authorization: Bearer`) y el rol.

<details open>
<summary><b>Generales</b></summary>
<br>

| Método y ruta | Qué hace |
|---|---|
| `GET /salud` | estado de la API y de la base (pública) |
| `GET /yo` | persona y roles; en el primer ingreso la registra |
| `GET /verificar/{codigo}` | verifica un documento por su QR (pública) |
| `POST /pagos/webhook` | aviso de Stripe (sin sesión, con firma) |

</details>

<details>
<summary><b>Estudiante</b></summary>
<br>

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

</details>

<details>
<summary><b>Docente</b></summary>
<br>

| Método y ruta | Qué hace |
|---|---|
| `GET /docente/inicio` · `GET /docente/secciones` | portada y secciones del periodo |
| `GET /secciones/{id}/alumnos` | alumnos con notas y asistencia |
| `GET` · `PUT /secciones/{id}/formula` | fórmula de calificación |
| `GET` · `PUT /secciones/{id}/notas` · `GET .../notas/excel` | registro de notas y su Excel |
| `GET /secciones/{id}/sesiones` · `GET` · `PUT .../sesiones/{horario_id}/{semana}` | asistencia por sesión |
| `GET /docente/material` · `POST /secciones/{id}/material` · `POST .../material/enlaces` | material, subir archivo o sílabo y agregar enlace |
| `PATCH` · `DELETE /material/{id}` | renombrar o quitar material |

</details>

## Decisiones técnicas

| Decisión | Motivo |
|---|---|
| FastAPI en lugar de Rust con Axum | Las reglas de matrícula se desarrollan más rápido en Python, y con unos 100 usuarios no hace falta el rendimiento extra |
| PostgreSQL real en las pruebas, no un doble | Los cupos y las restricciones se comportan distinto en un doble. La autenticación se reemplaza con `dependency_overrides` |
| El pago solo lo escribe el webhook | La fila de la deuda se bloquea y el id del pago es único, así que un aviso repetido de Stripe no duplica nada |
| Stripe solo con tarjeta | La tarjeta confirma al instante, así que basta un evento |
| `BackgroundTasks`, sin Celery | Con esta escala alcanza; Celery o Redis solo si hace falta |
| Seed con `random` fijo y sin Faker | Los `id` salen iguales en cada corrida, y Faker no trae nombres peruanos |
| Las migraciones se aplican al arrancar el contenedor | El plan gratuito de Render no tiene shell ni comando previo al despliegue. Es una sola instancia, así que no hay carreras |

Más decisiones en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Stack

Python 3.13, FastAPI y Pydantic. SQLAlchemy 2.1 asíncrono con asyncpg, PostgreSQL 18 y Alembic. WeasyPrint para el PDF,
segno para el QR y openpyxl para el Excel. Clerk para la sesión, Stripe en modo prueba para los pagos y Cloudinary para
los archivos. pytest, Ruff, pyright e import-linter para la calidad; uv y Docker como herramientas.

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
[docs/SETUP.md](docs/SETUP.md).

> **Ojo:** si usas el mismo Clerk que la app publicada, `app.seed.clerk` puede cambiar la contraseña de una cuenta en línea.

### Calidad

Es lo que corre el CI, que además prueba subir y bajar las migraciones:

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

Render y Vercel despliegan la rama `main`; el contenedor aplica las migraciones antes de servir. Las claves se cargan
en los paneles de cada servicio, nunca en git. Orden de los pasos: [docs/SETUP.md, «Despliegue»](docs/SETUP.md#10-despliegue).

## Documentación

- [SYSTEM-DESIGN](docs/SYSTEM-DESIGN.md): requisitos, reglas y flujos.
- [ARCHITECTURE](docs/ARCHITECTURE.md): capas, módulos, sesión, PDF y archivos.
- [MODELO-DATOS](docs/MODELO-DATOS.md): tablas y relaciones.
- [SETUP](docs/SETUP.md): instalación, comandos y despliegue.
- [changelog](changelog/): una entrada por cada cambio.

Hecho por [Leandro Rojas](https://github.com/leandro291) · [Licencia MIT](LICENSE)
