# MODELO-DATOS · sga-backend

Única fuente de tablas, columnas y relaciones de la BD. Requisitos y reglas: [SYSTEM-DESIGN.md](SYSTEM-DESIGN.md).
Módulos y capas: [ARCHITECTURE.md](ARCHITECTURE.md). Spec de origen: `2026-12-06-modelo-datos.md`.

## 1. Convenciones

- Nombres en español, `snake_case` y en singular.
- PK `id bigint` de identidad (`GENERATED ALWAYS AS IDENTITY`). Excepciones: los puentes y las entidades débiles
  (`tema_semana`, `unidad`, `asistencia`, `calificacion`) llevan PK compuesta; los subtipos (`docente`, `estudiante`)
  y `acta` (1:0..1 con su sección) usan la FK como PK.
- Instantes en `timestamptz` (UTC; Lima es UTC-5), fechas académicas en `date`, horas de clase en `time`.
- Listas cerradas en `varchar` con CHECK (sección 4), no tipos `enum` de PostgreSQL.
- Montos en `integer` de céntimos (S/ 12.50 = `1250`); moneda en código ISO de tres letras en minúscula (`pen`).
- Columnas obligatorias por defecto; el comentario `opcional` del diagrama marca las que admiten nulo.
- La BD no guarda contraseñas (Clerk) ni archivos (Cloudinary). `usuario.clerk_user_id` guarda el id de Clerk
  (`user_…`); en Clerk, `external_id` = `persona.id`, que llega como claim del token (ARCHITECTURE §6).

## 2. Diagrama

```mermaid
erDiagram
    auditoria {
        bigint id PK
        bigint usuario_id "sin FK"
        varchar accion
        varchar tabla
        bigint registro_id
        jsonb cambios
        timestamptz ocurrido_en
    }
    organizacion {
        bigint id PK
        bigint padre_id FK "opcional: nulo en la raíz"
        varchar nombre
        varchar tipo
    }
    carrera {
        bigint id PK
        bigint escuela_id FK
        varchar nombre
    }
    sede {
        bigint id PK
        varchar nombre UK
    }
    aula {
        bigint id PK
        bigint sede_id FK
        varchar nombre
    }
    persona {
        bigint id PK
        varchar nombres
        varchar apellido_paterno
        varchar apellido_materno
        varchar correo UK
        varchar stripe_customer_id UK "fase futura; opcional"
    }
    usuario {
        bigint id PK
        bigint persona_id FK, UK
        varchar clerk_user_id UK
    }
    rol {
        bigint id PK
        varchar nombre UK
    }
    usuario_rol {
        bigint usuario_id PK, FK
        bigint rol_id PK, FK
        bigint organizacion_id PK, FK
    }
    docente {
        bigint persona_id PK, FK
        varchar grado
        bigint departamento_id FK
    }
    plan_estudios {
        bigint id PK
        bigint carrera_id FK
        varchar nombre
        varchar resolucion UK
        char(5) vigente_desde
        varchar estado
        smallint creditos_electivos
    }
    curso {
        bigint id PK
        bigint plan_id FK
        varchar codigo
        varchar nombre
        smallint ciclo
        smallint creditos
        varchar condicion
        smallint horas_teoria
        smallint horas_practica
        smallint horas_laboratorio
    }
    prerrequisito {
        bigint curso_id PK, FK
        bigint requisito_id PK, FK
        varchar tipo
    }
    equivalencia {
        bigint curso_id PK, FK
        bigint equivalente_id PK, FK
        varchar tipo
    }
    periodo {
        bigint id PK
        char(5) codigo UK
        date inicio
        date fin
        smallint max_creditos
    }
    evento_calendario {
        bigint id PK
        bigint periodo_id FK
        varchar tipo
        varchar nombre
        date inicio
        date fin
    }
    seccion {
        bigint id PK
        bigint periodo_id FK
        bigint curso_id FK
        varchar codigo
        bigint docente_id FK
        smallint cupo
        varchar enlace_clase "opcional"
    }
    grupo {
        bigint id PK
        bigint seccion_id FK
        varchar codigo
        smallint cupo
    }
    horario {
        bigint id PK
        bigint seccion_id FK "opcional"
        bigint grupo_id FK "opcional"
        char(1) tipo
        smallint dia
        time hora_inicio
        time hora_fin
        bigint aula_id FK
    }
    tema_semana {
        bigint seccion_id PK, FK
        smallint semana PK
        varchar tema
    }
    material {
        bigint id PK
        bigint seccion_id FK
        smallint semana "opcional: nula en el sílabo"
        varchar tipo
        varchar(120) titulo
        varchar url "opcional"
        varchar cloudinary_asset_id UK "opcional"
        varchar cloudinary_public_id "opcional"
        varchar cloudinary_resource_type "opcional"
        bigint cloudinary_version "opcional"
        varchar formato "opcional"
        integer bytes "opcional"
        timestamptz publicado_en "opcional"
    }
    estudiante {
        bigint persona_id PK, FK
        char(10) codigo UK
        bigint plan_id FK
        bigint sede_id FK
        bigint periodo_ingreso_id FK
        boolean deuda_pendiente "se borra en la fase futura"
    }
    matricula {
        bigint id PK
        varchar numero UK
        bigint estudiante_id FK
        bigint periodo_id FK
        varchar tipo
        varchar estado
        smallint ciclo
        timestamptz completada_en "opcional"
        bigint excepcion_deuda_autorizada_por FK "fase futura; opcional"
    }
    detalle_matricula {
        bigint id PK
        bigint matricula_id FK
        bigint seccion_id FK
        varchar estado
    }
    detalle_matricula_grupo {
        bigint detalle_id PK, FK
        bigint grupo_id PK, FK
    }
    unidad {
        bigint seccion_id PK, FK
        smallint numero PK
        varchar nombre
    }
    evaluacion {
        bigint id PK
        bigint seccion_id FK
        varchar codigo
        varchar nombre
        smallint peso
        smallint unidad_numero FK "opcional"
        timestamptz publicada_en "opcional"
    }
    calificacion {
        bigint evaluacion_id PK, FK
        bigint detalle_id PK, FK
        numeric nota
    }
    acta {
        bigint seccion_id PK, FK
        timestamptz cerrada_en
        bigint cerrada_por FK
    }
    asistencia {
        bigint horario_id PK, FK
        smallint semana PK
        bigint detalle_id PK, FK
        char(1) estado
        timestamptz registrada_en
    }
    tipo_tramite {
        bigint id PK
        varchar nombre UK
        varchar area
        integer costo_centimos "pasa a concepto_pago en la fase futura"
    }
    tramite {
        bigint id PK
        varchar numero UK
        bigint estudiante_id FK
        bigint tipo_tramite_id FK
        timestamptz enviado_en
        timestamptz pagado_en "opcional"
        timestamptz recibido_en "opcional"
        timestamptz finalizado_en "opcional"
    }
    documento {
        bigint id PK
        varchar codigo_verificacion UK
        timestamptz emitido_en
        bigint matricula_id FK "opcional"
        bigint tramite_id FK "opcional"
    }
    concepto_pago {
        bigint id PK "fase futura"
        varchar nombre UK "fase futura"
        integer monto_centimos "fase futura"
        char(3) moneda "fase futura"
    }
    deuda {
        bigint id PK "fase futura"
        bigint persona_id FK "fase futura"
        bigint concepto_id FK "fase futura"
        bigint periodo_id FK "fase futura; opcional"
        varchar codigo_pago UK "fase futura"
        integer monto_centimos "fase futura"
        char(3) moneda "fase futura"
        date emitida_el "fase futura"
        date vence_el "fase futura"
    }
    pago {
        bigint id PK "fase futura"
        bigint deuda_id FK "fase futura"
        varchar stripe_payment_intent_id UK "fase futura"
        varchar estado "fase futura"
        integer monto_centimos "fase futura"
        char(3) moneda "fase futura"
        varchar recibo UK "fase futura; opcional"
        timestamptz pagado_en "fase futura; opcional"
    }

    organizacion |o--o{ organizacion : "padre de"
    organizacion ||--o{ carrera : "escuela de"
    sede ||--o{ aula : "tiene"
    persona ||--o| usuario : "tiene cuenta"
    usuario ||--o{ usuario_rol : "tiene"
    rol ||--o{ usuario_rol : "se asigna en"
    organizacion ||--o{ usuario_rol : "limita"
    persona ||--o| docente : "es"
    organizacion ||--o{ docente : "departamento de"
    carrera ||--o{ plan_estudios : "tiene"
    plan_estudios ||--o{ curso : "incluye"
    curso ||--o{ prerrequisito : "exige"
    curso ||--o{ prerrequisito : "es requisito en"
    curso ||--o{ equivalencia : "tiene"
    curso ||--o{ equivalencia : "es equivalente en"
    periodo ||--o{ evento_calendario : "agenda"
    periodo ||--o{ seccion : "programa"
    curso ||--o{ seccion : "se dicta en"
    docente ||--o{ seccion : "dicta"
    seccion ||--o{ grupo : "se divide en"
    seccion |o--o{ horario : "tiene"
    grupo |o--o{ horario : "tiene"
    aula ||--o{ horario : "aloja"
    seccion ||--o{ tema_semana : "planifica"
    seccion ||--o{ material : "publica"
    persona ||--o| estudiante : "es"
    plan_estudios ||--o{ estudiante : "rige a"
    sede ||--o{ estudiante : "inscribe"
    periodo ||--o{ estudiante : "es ingreso de"
    estudiante ||--o{ matricula : "hace"
    periodo ||--o{ matricula : "abre"
    usuario |o--o{ matricula : "autoriza excepción de deuda"
    matricula ||--o{ detalle_matricula : "contiene"
    seccion ||--o{ detalle_matricula : "recibe"
    detalle_matricula ||--o{ detalle_matricula_grupo : "elige"
    grupo ||--o{ detalle_matricula_grupo : "recibe"
    seccion ||--o{ unidad : "se divide en"
    seccion ||--o{ evaluacion : "evalúa con"
    unidad |o--o{ evaluacion : "agrupa"
    evaluacion ||--o{ calificacion : "se califica en"
    detalle_matricula ||--o{ calificacion : "recibe"
    seccion ||--o| acta : "se cierra en"
    usuario ||--o{ acta : "cierra"
    horario ||--o{ asistencia : "registra"
    detalle_matricula ||--o{ asistencia : "tiene"
    estudiante ||--o{ tramite : "solicita"
    tipo_tramite ||--o{ tramite : "clasifica"
    matricula |o--o{ documento : "acredita"
    tramite |o--o{ documento : "emite"
    persona ||--o{ deuda : "debe"
    concepto_pago ||--o{ deuda : "origina"
    periodo |o--o{ deuda : "corresponde a"
    deuda ||--o{ pago : "se paga con"
```

**Leyenda.** `PK`, `FK` y `UK` son clave primaria, foránea y única. `opcional` admite nulo. `fase futura` marca lo que
solo se dibuja y no se construye todavía: las tablas `concepto_pago`, `deuda` y `pago`, y las columnas
`persona.stripe_customer_id` y `matricula.excepcion_deuda_autorizada_por` (sección 7). Nombres de FK que no repiten
la tabla: `escuela_id` y `departamento_id` → `organizacion`; `docente_id` → `docente`; `estudiante_id` →
`estudiante`; `plan_id` → `plan_estudios`; `requisito_id` y `equivalente_id` → `curso`; `periodo_ingreso_id` →
`periodo`; `detalle_id` → `detalle_matricula`; `concepto_id` → `concepto_pago`; `cerrada_por` y
`excepcion_deuda_autorizada_por` → `usuario`; `evaluacion(seccion_id, unidad_numero)` → `unidad(seccion_id, numero)`.

## 3. Tablas por módulo

Módulos de abajo hacia arriba (orden de [ARCHITECTURE.md](ARCHITECTURE.md) §4). Una FK solo apunta al mismo
módulo o a uno de abajo; los de una misma fila no se apuntan entre sí.

| Tabla | Módulo | Origen (RF, regla o pantalla del lienzo) |
|---|---|---|
| `auditoria` | `auditoria` | RF-04, RF-23; «Historial de cambios» de la matrícula |
| `organizacion` | `estructura_academica` | RF-02, RF-05; «Escuela», «Departamento» |
| `carrera` | `estructura_academica` | RF-05 |
| `sede` | `estructura_academica` | RF-05; «Sede Callao» |
| `aula` | `estructura_academica` | RF-12, regla 5 |
| `persona` | `identidad` | RF-01; nombres y apellidos de estudiante y docente |
| `usuario` | `identidad` | RF-01 (Clerk) |
| `rol` | `identidad` | RF-02, RF-03 |
| `usuario_rol` | `identidad` | RF-02, RF-03 |
| `docente` | `identidad` | RF-12, RF-37; «Dr. Jorge Villanueva» |
| `plan_estudios` | `planes_estudio` | RF-06, RF-09, regla 7 |
| `curso` | `planes_estudio` | RF-07 |
| `prerrequisito` | `planes_estudio` | RF-08, regla 1 |
| `equivalencia` | `planes_estudio` | pestaña de Plan Académico (equivalencias con el plan 2026) |
| `periodo` | `programacion` | RF-10, regla 2 |
| `evento_calendario` | `programacion` | RF-10; matrícula del 15 al 26 de marzo, fin del registro de la Unidad 4 |
| `seccion` | `programacion` | RF-11, RF-12, RF-37, RF-38, regla 4 |
| `grupo` | `programacion` | RF-11, regla 4; grupos 90G y 02P |
| `horario` | `programacion` | RF-12, regla 5 |
| `tema_semana` | `programacion` | RF-37; temas por semana del lienzo |
| `material` | `programacion` | RF-37, RF-38; «Sílabo y material» |
| `concepto_pago` | `pagos` (fase futura) | detalle de deudas del lienzo |
| `deuda` | `pagos` (fase futura) | RF-35, regla 3; concepto, emisión, vencimiento y código de pago |
| `pago` | `pagos` (fase futura) | recibos, «Pagado en 2026» |
| `estudiante` | `matricula` | RF-16, RF-35, reglas 3 y 7 |
| `matricula` | `matricula` | RF-16 a RF-20; N.º 52-1068204, ciclo 06 de la constancia |
| `detalle_matricula` | `matricula` | RF-16, RF-18 |
| `detalle_matricula_grupo` | `matricula` | RF-16, regla 4; cupos por grupo |
| `unidad` | `evaluacion` | RF-21; nombres de unidad del lienzo |
| `evaluacion` | `evaluacion` | RF-21, RF-22; P1U1, EP, EF; «Publicada» o «Borrador» |
| `calificacion` | `evaluacion` | RF-22, RF-24 |
| `acta` | `evaluacion` | RF-23, regla 6 |
| `asistencia` | `asistencia` | RF-26, RF-27, regla 8 |
| `tipo_tramite` | `tramites` | RF-31; S/ 12.50, «Gestor URA» |
| `tramite` | `tramites` | RF-31; TA-1338412, de Enviado a Finalizado |
| `documento` | `constancias` | RF-19, RF-32 |

`reportes` no tiene tablas: solo lee (RF-13, RF-25, RF-28, RF-29, RF-46, RF-47).

## 4. Restricciones que el diagrama no muestra

**CHECK de listas cerradas y rangos**
- `organizacion.tipo` ∈ {universidad, facultad, escuela, departamento}; `padre_id` nulo solo en la raíz.
- `usuario_rol`: un rol global usa la organización raíz, así la PK de tres columnas queda sin nulos.
- `plan_estudios.estado` ∈ {vigente, cerrado}; `vigente_desde` y `periodo.codigo` con formato `AAAAX` (2023A, 2026B).
- `curso.condicion` ∈ {obligatorio, electivo}; `ciclo` ≥ 1; `creditos` > 0; horas T, P y L ≥ 0.
- `prerrequisito.tipo` ∈ {prerrequisito, correquisito}; `equivalencia.tipo` ∈ {directa, contenido}. En ambas, un
  curso no se apunta a sí mismo.
- `periodo`: `fin` > `inicio`; `max_creditos` > 0. `evento_calendario.tipo` ∈ {matricula, clases, evaluaciones,
  cierre_actas}; `fin` ≥ `inicio`.
- `seccion.cupo` y `grupo.cupo` > 0.
- `horario.tipo` ∈ {T, P, L}; `dia` entre 1 (lunes) y 7; `hora_fin` > `hora_inicio`.
- `tema_semana.semana`, `material.semana` y `asistencia.semana` entre 1 y 16.
- `material.tipo` ∈ {silabo, archivo, enlace, grabacion}; `cloudinary_resource_type` ∈ {image, video, raw};
  `bytes` ≤ 52 428 800 (50 MB).
- `estudiante.codigo`: 10 dígitos.
- `matricula.tipo` ∈ {regular, extemporanea}; `estado` ∈ {borrador, completado, rectificado, anulado}.
- `detalle_matricula.estado` ∈ {matriculado, retirado}.
- `evaluacion.peso` entre 1 y 100; `calificacion.nota` `numeric(4,2)` entre 0 y 20.
- `asistencia.estado` ∈ {A, T, F, J} (asistió, tardanza, falta, justificada).
- Montos (`costo_centimos`, `monto_centimos`) ≥ 0. Fase futura: `deuda.vence_el` ≥ `emitida_el`.
- `pago.estado` ∈ {requires_payment_method, requires_confirmation, requires_action, processing, requires_capture,
  canceled, succeeded}: los estados del PaymentIntent de Stripe.

**UK compuestas**
- `aula (sede_id, nombre)`, `curso (plan_id, codigo)`, `seccion (periodo_id, curso_id, codigo)`,
  `grupo (seccion_id, codigo)`, `matricula (estudiante_id, periodo_id)`, `detalle_matricula (matricula_id,
  seccion_id)`, `evaluacion (seccion_id, codigo)`, `material (seccion_id, semana, titulo)`.

**Exactamente uno**
- `horario`: `num_nonnulls(seccion_id, grupo_id) = 1`.
- `documento`: `num_nonnulls(matricula_id, tramite_id) = 1`.

**`material` según su tipo**
- `enlace` o `grabacion`: `url` obligatoria y columnas `cloudinary_*`, `formato` y `bytes` nulas.
- `silabo` o `archivo`: `url` nula; `cloudinary_asset_id`, `cloudinary_public_id`, `cloudinary_resource_type`,
  `cloudinary_version` y `bytes` obligatorias (`formato` puede faltar en archivos `raw`).
- `semana` es nula si y solo si `tipo = 'silabo'`. Un sílabo por sección: índice único parcial
  `UNIQUE (seccion_id) WHERE tipo = 'silabo'`.

**Lo valida el servicio, no la BD**
- `persona.correo` termina en `@unac.edu.pe` (lo valida el backend; ver ARCHITECTURE §6).
- `carrera.escuela_id` apunta a una organización de tipo `escuela`; `docente.departamento_id`, a una de tipo
  `departamento`.
- `calificacion` y `asistencia`: el detalle es de la misma sección que la evaluación o el horario.
- `detalle_matricula_grupo`: el grupo es de la sección del detalle. Cupos, cruces, créditos y prerrequisitos
  (reglas 1 a 5) los valida el servicio de `matricula`.

## 5. Normalización

**1FN: valores atómicos, sin listas en una celda.**
- `persona` separa `nombres`, `apellido_paterno` y `apellido_materno`, no «Villanueva Ríos, Jorge».
- El horario es una fila por bloque en `horario`, no el texto «(T) Lun 08:00–11:20 · (P) …».
- Los prerrequisitos van en el puente `prerrequisito`, no en una celda «ISEE401,ISEE407».
- `auditoria.cambios` es `jsonb`, pero se lee siempre entero, como un solo valor: no se consulta por dentro.

**2FN: en las PK compuestas, cada columna depende de la clave entera.**
- `asistencia (horario_id, semana, detalle_id)` no guarda la fecha: dependería solo de `(horario_id, semana)`.
- `calificacion (evaluacion_id, detalle_id)` no guarda el nombre del curso: dependería solo de `evaluacion_id`.
- `usuario_rol`, `prerrequisito`, `equivalencia`, `tema_semana` y `unidad` solo guardan lo que depende de su clave.

**3FN: ninguna columna depende de otra que no sea la clave.**
- `horario` pertenece a una sección **o** a un grupo: si guardara los dos, la sección dependería del grupo.
- `grupo` no tiene `docente_id`: teoría, práctica y laboratorio heredan el docente de la sección.
- `estudiante` no guarda la carrera: sale de su plan (`plan_estudios.carrera_id`).
- `documento` no guarda al estudiante: sale de su matrícula o de su trámite.
- `tramite` no guarda su estado: es el de la última fecha llena (`enviado_en` → `pagado_en` → `recibido_en` →
  `finalizado_en`).
- `material` no guarda `secure_url`: se rearma desde `cloudinary_public_id` (sección 8).
- En la fase futura, `estudiante.deuda_pendiente` desaparece porque se deriva de `deuda` y `pago` (sección 7).

**Parecen derivados, pero se guardan a propósito.**
- `matricula.ciclo` es el ciclo fijado en la constancia al matricular; no es el «ciclo actual» de la sección 6, que
  cambia con el avance.
- Fase futura: `deuda.monto_centimos` y `moneda` son el precio al emitirla (el `concepto_pago` puede cambiar después);
  `pago.monto_centimos` es lo que cobró Stripe, no una copia de la deuda.

## 6. Lo que se calcula y no se guarda

- Promedios por unidad, de la sección, ponderado y acumulado; orden de mérito y su N.º de registro (OM-2026A-002).
- Cupos ocupados de sección y grupo (se cuentan los `detalle_matricula` y `detalle_matricula_grupo`).
- Estado de cada curso en el avance curricular (aprobado, pendiente) y créditos acumulados y electivos.
- Ciclo actual del estudiante, fecha de cada sesión (inicio del periodo + semana + día) y tipo de hora del curso
  (de sus horas T, P y L).
- Estado de un trámite (sección 5) y de una deuda (fase futura: pagada si tiene un `pago` `succeeded`).
- «Publicada» o «Borrador» de una evaluación (de `publicada_en`).
- «Historial de cambios» de la matrícula (de `auditoria`).
- `secure_url` de Cloudinary.

## 7. Fase futura: pagos con Stripe

Hoy rige el dato fijo `estudiante.deuda_pendiente`, que pone el seed; la excepción autorizada de la regla 3 se
simula cambiándolo (SYSTEM-DESIGN §1). Al construir pagos (módulo `pagos`, entre `programacion` y `matricula`):

- `concepto_pago` lista lo que se cobra; `tipo_tramite.costo_centimos` pasa a un concepto.
- `deuda` apunta a `persona` (no a `estudiante`), al concepto y, si aplica, a un periodo. Lleva `codigo_pago` único,
  monto, moneda, `emitida_el` y `vence_el`. El monto es el precio al emitirla: no se lee del concepto, que puede
  cambiar.
- `pago` guarda cada intento de Stripe: `stripe_payment_intent_id` único, su estado, monto (lo que cobró Stripe),
  moneda, `recibo` y `pagado_en`. `persona.stripe_customer_id` enlaza al cliente de Stripe.
- Se borra `estudiante.deuda_pendiente`. La matrícula pregunta si la persona tiene una deuda sin un `pago`
  `succeeded`: el dato se deriva y no se duplica (3FN).
- Excepción autorizada: `matricula.excepcion_deuda_autorizada_por` (FK → `usuario`) dice quién la autorizó; el
  cuándo queda en `auditoria`. La deuda no se borra ni se condona: solo se permite matricular.
- Por confirmar al construir: que PEN esté disponible en la cuenta de prueba de Stripe.

## 8. Archivos en Cloudinary

El sílabo y los archivos del material se suben a Cloudinary; la BD no guarda binarios. `material` guarda lo que
devuelve la subida:

| Columna | Campo de Cloudinary | Nota |
|---|---|---|
| `cloudinary_asset_id` | `asset_id` | único; no cambia nunca |
| `cloudinary_public_id` | `public_id` | cambia al renombrar o mover el archivo |
| `cloudinary_resource_type` | `resource_type` | image, video o raw |
| `cloudinary_version` | `version` | marca de tiempo Unix: `bigint` |
| `formato` | `format` | puede faltar en `raw` |
| `bytes` | `bytes` | tope de 50 MB |

`secure_url` no se guarda: el SDK la rearma desde `public_id` (guardarla duplicaría un dato). Al instalar Cloudinary,
`.env.example` lleva solo el nombre `CLOUDINARY_URL`. Si los archivos deben ser privados (`type=authenticated` con
URL firmada) se decide entonces; no cambia las columnas.
