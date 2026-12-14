<div align="center">

<img src="docs/logo.svg" alt="Logo de SGA" width="88">

<h1>SGA API</h1>

<p><b>Backend de la intranet académica SGA</b><br>
Aplica las reglas de matrícula, pagos, notas y asistencia, y emite constancias en PDF con QR verificable.</p>

[![App publicada](https://img.shields.io/badge/app-sga.leandrorojas.tech-0064ae?style=flat-square)](https://sga.leandrorojas.tech)
[![Python](https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169e1?style=flat-square&logo=postgresql&logoColor=white)](https://www.postgresql.org)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1-d71f00?style=flat-square&logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-555?style=flat-square)](LICENSE)

[Ver la app](https://sga.leandrorojas.tech) · [Interfaz (sga-frontend)](https://github.com/leandro291/sga-frontend) · [Documentación](docs/)

<br>

<table>
<tr>
<td align="center" width="25%"><h3>39</h3><sub>tablas en PostgreSQL</sub></td>
<td align="center" width="25%"><h3>10</h3><sub>módulos de negocio</sub></td>
<td align="center" width="25%"><h3>390+</h3><sub>pruebas contra una base real</sub></td>
<td align="center" width="25%"><h3>4</h3><sub>capas verificadas en CI</sub></td>
</tr>
</table>

</div>

## Contenido

- [Arquitectura](#arquitectura)
- [Flujos principales](#flujos-principales)
- [Documentos en PDF](#documentos-en-pdf)
- [Reglas de negocio](#reglas-de-negocio)
- [Endpoints](#endpoints)
- [Stack](#stack)
- [Decisiones técnicas](#decisiones-técnicas)
- [Instalación](#instalación)
- [Despliegue](#despliegue)

## Arquitectura

<img src="docs/arquitectura.jpg" alt="Arquitectura de SGA" width="100%">

La API no guarda contraseñas: Clerk autentica y la API decide qué puede hacer cada persona según su rol. El código está
en cuatro capas y las dependencias solo van hacia abajo; `import-linter` lo comprueba en cada pull request.

| Capa | Contenido |
|---|---|
| `app/main`, `app/seed` | Arranque de la API y datos de demostración |
| `app/api` | Rutas, permisos por rol y unión de módulos que no se importan entre sí |
| `app/modules` | Reglas de negocio y modelos, un módulo por dominio |
| `app/core` | Configuración, base de datos, fecha, Clerk, Stripe, Cloudinary y Excel |

<details>
<summary><b>Los 10 módulos de negocio</b></summary>
<br>

De arriba abajo; cada uno solo importa de los de abajo (`evaluacion` y `asistencia` no se importan entre sí).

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

## Flujos principales

### Matrícula

Mientras el estudiante arma su borrador, la API no deja elegir una sección sin cupo. Al completar, revisa deudas,
prerrequisitos y correquisitos, el máximo de créditos y los cruces de horario. Si algo no cumple, responde con la lista
de **todos** los motivos; si todo cuadra, la matrícula queda completada y ya no se cambia.

```mermaid
flowchart LR
    A[Borrador] --> B[Elige secciones]
    B --> C{¿Cumple todas las reglas?}
    C -- No --> D[Lista de motivos]
    D --> B
    C -- Sí --> E[Matrícula completada]
    E --> F[Constancia en PDF con QR]
```

### Pago

La API nunca marca una deuda como pagada por su cuenta: el pago lo registra solo el aviso firmado de Stripe, una sola
vez aunque el aviso se repita.

```mermaid
sequenceDiagram
    autonumber
    actor E as Estudiante
    participant A as API
    participant S as Stripe
    E->>A: Pagar deuda
    A->>S: Crea la página de pago
    S-->>E: Página de pago
    E->>S: Paga con tarjeta
    S->>A: Webhook firmado
    A->>A: Verifica la firma y registra el pago
    A-->>E: Deuda saldada
```

## Documentos en PDF

<img src="docs/documentos-pdf.png" alt="Constancia de matrícula y reconocimiento al mérito" width="100%">

La **constancia de matrícula** lleva un QR que abre una página pública de verificación. El **reconocimiento al mérito**
se emite para los puestos 1 a 3. Ambos salen de las plantillas reales del proyecto (WeasyPrint); los de la imagen usan
datos ficticios y la constancia está recortada.

## Reglas de negocio

Las reglas viven en un solo lugar, la API, y cada una tiene pruebas.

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

## Endpoints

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

## Stack

| Área | Tecnologías |
|---|---|
| API | Python 3.13, FastAPI, Pydantic |
| Datos | PostgreSQL 18, SQLAlchemy 2.1 asíncrono con asyncpg, Alembic |
| Documentos | WeasyPrint (PDF), segno (QR), openpyxl (Excel) |
| Servicios externos | Clerk (sesión), Stripe en modo prueba (pagos), Cloudinary (archivos) |
| Calidad | pytest, Ruff, pyright, import-linter |
| Herramientas | uv, Docker |

## Decisiones técnicas

| Decisión | Motivo |
|---|---|
| FastAPI en lugar de Rust con Axum | Las reglas se desarrollan más rápido en Python, y con unos 100 usuarios no hace falta más rendimiento |
| PostgreSQL real en las pruebas | Los cupos y las restricciones se comportan distinto en un doble |
| El pago solo lo escribe el webhook | La deuda se bloquea al registrar y el id del pago es único: un aviso repetido no duplica nada |
| Stripe solo con tarjeta | La tarjeta confirma al instante, así basta un evento |
| `BackgroundTasks`, sin Celery | Con esta escala alcanza; Celery o Redis solo si hace falta |
| Seed con semilla fija y sin Faker | Los `id` salen iguales en cada corrida, y Faker no trae nombres peruanos |
| Migraciones al arrancar el contenedor | El plan gratuito de Render no tiene shell ni paso previo al despliegue |

Más en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Instalación

Requisitos: uv, Docker y las librerías de WeasyPrint (en Debian o Ubuntu:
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

Para iniciar sesión hace falta una aplicación propia de Clerk; Stripe (modo prueba) y Cloudinary solo se necesitan para
pagar y para subir material. Las variables están en [.env.example](.env.example) y los pasos en [docs/SETUP.md](docs/SETUP.md).

> [!WARNING]
> Si usas el mismo Clerk que la app publicada, `app.seed.clerk` puede cambiar la contraseña de una cuenta en línea.

### Calidad

Lo mismo que corre el CI en cada pull request, que además prueba subir y bajar las migraciones:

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

Cada cambio entra por un pull request a `develop` y pasa el CI; Render y Vercel despliegan la rama `main`. El
contenedor aplica las migraciones antes de servir y las claves se cargan en los paneles de cada servicio, nunca en git.
Pasos en [docs/SETUP.md](docs/SETUP.md#10-despliegue).

## Documentación

| Documento | Contenido |
|---|---|
| [SYSTEM-DESIGN](docs/SYSTEM-DESIGN.md) | Requisitos, reglas y flujos |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Capas, módulos, sesión, PDF y archivos |
| [MODELO-DATOS](docs/MODELO-DATOS.md) | Tablas y relaciones |
| [SETUP](docs/SETUP.md) | Instalación, comandos y despliegue |
| [changelog](changelog/) | Una entrada por cada cambio |

## Licencia

[MIT](LICENSE) · Hecho por [Leandro Rojas](https://github.com/leandro291). Es un proyecto académico; la API corre en el
plan gratuito de Render y la primera petición tras un rato sin uso puede tardar cerca de un minuto.
