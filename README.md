<div align="center">

<img src="docs/banner.svg" alt="SGA · API de la intranet académica" width="100%">

### Cada matrícula, cada pago y cada nota pasan por aquí, siempre con las mismas reglas.

<sub>La API de SGA decide, valida y deja constancia, para que nadie tenga que discutir con una planilla.</sub>

[![App publicada](https://img.shields.io/badge/app-sga.leandrorojas.tech-0064ae?style=for-the-badge&logo=vercel&logoColor=white)](https://sga.leandrorojas.tech)
[![Interfaz](https://img.shields.io/badge/interfaz-sga--frontend-149eca?style=for-the-badge&logo=react&logoColor=white)](https://github.com/leandro291/sga-frontend)

![Python](https://img.shields.io/badge/Python-3.13-3776ab?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.1_async-d71f00?style=flat-square&logo=sqlalchemy&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169e1?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-listo-2496ed?style=flat-square&logo=docker&logoColor=white)
![Clerk](https://img.shields.io/badge/Auth-Clerk-6c47ff?style=flat-square&logo=clerk&logoColor=white)
![Stripe](https://img.shields.io/badge/Pagos-Stripe_modo_prueba-635bff?style=flat-square&logo=stripe&logoColor=white)
![Ruff](https://img.shields.io/badge/Lint-Ruff-d7ff64?style=flat-square&logo=ruff&logoColor=black)
![Licencia MIT](https://img.shields.io/badge/licencia-MIT-lightgrey?style=flat-square)

[Un día en SGA](#-lo-que-pasa-detrás-de-cada-pantalla) · [Documentos](#-documentos-con-qr-verificable) · [Pagos](#-un-pago-de-principio-a-fin) · [Por qué](#-por-qué-esta-api) · [Arquitectura](#-arquitectura) · [Reglas](#-reglas-de-negocio) · [API](#-api) · [Stack](#-stack) · [Cómo correrlo](#-cómo-correrlo) · [Despliegue](#-despliegue) · [Documentación](#-documentación)

</div>

---

## ✨ Qué es

El **backend de SGA**, una intranet universitaria para estudiantes y docentes. Expone una API REST en español que
decide qué puede hacer cada persona y aplica las reglas académicas: prerrequisitos, créditos, cruces de horario,
cupos, deudas, fórmula de notas, inhabilitación por faltas y orden de mérito. También genera la constancia de
matrícula en **PDF con QR** y el reconocimiento del podio.

Es un proyecto académico, con datos ficticios. Las pantallas que consumen esta API están en
[sga-frontend](https://github.com/leandro291/sga-frontend#-capturas).

<div align="center">

<img src="docs/cifras.svg" alt="39 tablas, 10 módulos, más de 390 pruebas y 4 capas" width="100%">

</div>

## 🎬 Lo que pasa detrás de cada pantalla

Un día cualquiera en SGA, visto desde la API:

```mermaid
flowchart LR
    subgraph E["🎓 Estudiante"]
        direction TB
        E1["Ingresa con Google<br/>o con su código"] --> E2["Arma su matrícula"] --> E3["Paga su deuda<br/>en Stripe"] --> E4["Descarga su<br/>constancia con QR"]
    end
    subgraph D["👩‍🏫 Docente"]
        direction TB
        D1["Ve sus clases<br/>de hoy"] --> D2["Pasa asistencia<br/>de la sesión"] --> D3["Guarda notas:<br/>el alumno las ve al instante"]
    end
    subgraph P["⚙️ La API, sola"]
        direction TB
        P1["Cierra las actas<br/>al vencer la Unidad 4"] --> P2["Calcula el<br/>orden de mérito"]
    end
    E --> D --> P
```

### El camino de una matrícula

Mientras arma su borrador, la API no deja elegir una sección sin cupo. Al completar, revisa todo junto y, si algo
no cumple, responde con la lista de **todos** los motivos, no solo el primero. Si todo cuadra, la matrícula queda
completada y ya no se cambia.

```mermaid
flowchart LR
    A([Arma su borrador]) --> B["Elige secciones<br/>la API cuida el cupo"]
    B --> C{"Al completar revisa<br/>deudas · prerrequisitos y correquisitos<br/>máximo de créditos · cruces de horario"}
    C -- "algo falla" --> X[/"Responde con todos los motivos"/]
    X --> A
    C -- "todo cuadra" --> F([Matrícula completada])
    F --> G[[Constancia en PDF con QR verificable]]
```

## 📄 Documentos con QR verificable

La API genera en PDF la **constancia de matrícula**, con un QR que lleva a una página pública de verificación, y el
**reconocimiento al mérito** para quienes ocupan los puestos 1 a 3. Los de abajo salen de las plantillas reales del
proyecto, con datos ficticios.

<div align="center">

<img src="docs/documentos.png" alt="Constancia de matrícula con QR y reconocimiento al mérito, generados por la API" width="94%">

<sub>Constancia de matrícula (recortada) y reconocimiento al primer puesto · datos ficticios</sub>

</div>

## 💳 Un pago, de principio a fin

La API **nunca marca algo como pagado por su cuenta**: el pago lo escribe solo el aviso firmado de Stripe. Con eso,
ni una pantalla ni un clic pueden inventar que una deuda está saldada.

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

## 📸 Lo que mueve esta API

Estas pantallas de [sga-frontend](https://github.com/leandro291/sga-frontend) consumen la API. Todo lo que ves viene de ella.

<div align="center">

<img src="docs/capturas/matricula.png" alt="Matrícula del estudiante" width="88%">

<sub><b>Matrícula</b> · cada selección se valida en la API</sub>

<br><br>

<img src="docs/capturas/calificaciones.png" alt="Calificaciones del estudiante" width="88%">

<sub><b>Calificaciones</b> · el promedio lo calcula la API con la misma fórmula del docente</sub>

<br><br>

<img src="docs/capturas/registro-notas.png" alt="Registro de notas del docente" width="88%">

<sub><b>Registro de notas</b> · un guardado es todo o nada y queda en auditoría</sub>

</div>

## 💡 Por qué esta API

<table>
  <tr>
    <td width="33%" valign="top">
      <h4>🛡️ Las reglas viven en un solo lugar</h4>
      Prerrequisitos, créditos, cruces, cupos, deudas y faltas se deciden aquí, no en la pantalla. Cualquier cliente recibe las mismas respuestas.
    </td>
    <td width="33%" valign="top">
      <h4>🧱 Capas que no se rompen</h4>
      <code>main → api → modules → core</code>, con las dependencias verificadas por <b>import-linter</b> en cada pull request.
    </td>
    <td width="33%" valign="top">
      <h4>✅ Probada contra PostgreSQL real</h4>
      Más de 390 pruebas, sin servicios externos: Stripe y Cloudinary van simulados y los pagos solo los escribe el webhook firmado.
    </td>
  </tr>
</table>

## 🏛️ Arquitectura

<div align="center">

<img src="docs/arquitectura.jpg" alt="Arquitectura de SGA: frontend en Vercel, API en Render, y los servicios Clerk, Stripe, Cloudinary y Neon" width="100%">

<sub>De izquierda a derecha: quién usa el sistema, el frontend, la API con sus módulos y los servicios externos.
Abajo, el camino de un cambio hasta producción.</sub>

</div>

La API no guarda contraseñas: **Clerk autentica** y la API decide qué puede hacer cada persona según su rol en la base.

### Capas y módulos

Las dependencias van solo hacia abajo, y `import-linter` lo comprueba en CI:

<div align="center">

<img src="docs/capas.svg" alt="Capas de la API: main y seed, api, modules y core" width="92%">

</div>

| Capa | Qué contiene |
|---|---|
| `app/api` | rutas, permisos por rol y unión de módulos que no se importan entre sí |
| `app/modules` | reglas de negocio y modelos, por dominio |
| `app/core` | configuración, base de datos, fecha, Clerk, Stripe, Cloudinary y Excel |
| `app/seed` | datos de demo (ficticios) y altas |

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

## 📐 Reglas de negocio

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

## 🔌 API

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
<summary><b>🎓 Estudiante</b></summary>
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
<summary><b>👩‍🏫 Docente</b></summary>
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

## 🧱 Stack

<div align="center">

<img src="docs/stack.svg" alt="Stack: Python, FastAPI, PostgreSQL, SQLAlchemy, WeasyPrint, Clerk, Stripe, Cloudinary, pytest, Ruff, pyright, uv y Docker" width="92%">

</div>

## 🚀 Cómo correrlo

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

### ✅ Calidad

Lo que corre el CI, que además prueba subir y bajar las migraciones:

<div align="center">

<img src="docs/calidad.svg" alt="Controles de calidad: ruff, pyright, import-linter, pytest y alembic check" width="100%">

</div>

```bash
docker compose exec db createdb -U sga sga_test   # una sola vez
uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run lint-imports && uv run pytest
uv run alembic check                              # modelos y migraciones coinciden
```

## ☁️ Despliegue

```mermaid
flowchart LR
    D["feature/…"] -- "pull request" --> CI{{"CI: ruff · pyright<br/>import-linter · pytest"}}
    CI --> DEV["develop"]
    DEV --> MAIN["main"]
    MAIN --> R["Render<br/>API en Docker<br/>aplica migraciones"]
    MAIN --> V["Vercel<br/>frontend"]
    R --> N[("Neon<br/>PostgreSQL")]
```

| Pieza | Servicio |
|---|---|
| Frontend | Vercel |
| API | Render, con el [Dockerfile](Dockerfile) y el Blueprint [render.yaml](render.yaml) |
| Base de datos | Neon (PostgreSQL) |

Render y Vercel despliegan la rama `main`; el contenedor aplica las migraciones antes de servir. Las claves se
cargan en los paneles de cada servicio, nunca en git. Orden de los pasos: [docs/SETUP.md, «Despliegue»](docs/SETUP.md#10-despliegue).

## 📚 Documentación

| Documento | Para qué |
|---|---|
| [SYSTEM-DESIGN](docs/SYSTEM-DESIGN.md) | requisitos, reglas y flujos |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | capas, módulos, sesión, PDF y archivos |
| [MODELO-DATOS](docs/MODELO-DATOS.md) | tablas y relaciones |
| [SETUP](docs/SETUP.md) | instalación, comandos y despliegue |
| [changelog](changelog/) | una entrada por cada cambio |

---

<div align="center">

**Hecho para que matricularse deje de ser un trámite.**

Hecho por [Leandro Rojas](https://github.com/leandro291) · [Licencia MIT](LICENSE)

</div>
