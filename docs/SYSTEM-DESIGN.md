# SYSTEM-DESIGN · SGA

Qué hace el sistema: alcance, roles, requisitos, reglas, datos y flujos. Es el único documento de este tipo del
proyecto; el front lo enlaza. Cómo está hecho el backend: [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Visión y alcance

Intranet académica universitaria para estudiantes y docentes, sin panel administrativo ni trámites en el MVP: ambos
gestionan el ciclo académico (matrícula, horarios, notas, asistencia y avance curricular). Cubre varias facultades,
escuelas y sedes, con la UNAC como referencia y sus reglamentos. Es un proyecto académico.

**Regla de datos.** Docentes y estudiantes del seed: ficticios, con correos `@unac.edu.pe` inventados. Los estudiantes
que el director invita a la demo en línea son **reales**: antes de agregarlos se les pide permiso, sus datos nunca entran
a git, logs, PRs ni capturas, y se borran (a mano, en Neon, Clerk y Stripe) al terminar o si lo piden (SETUP §10).

- **Incluido:** las pantallas del lienzo «SGA · Rediseño visual». **Estudiante:** espacio de trabajo; matrícula
  (borrador, completado) y constancia en PDF con QR; deudas y pago con Stripe en modo prueba; mis cursos; horario; sílabo y
  material; calificaciones; asistencia; plan académico con equivalencias; orden de mérito y reconocimiento en PDF sin
  QR. **Docente:** espacio de trabajo; secciones y alumnos; horario; notas (fórmula editable y publicación por
  unidad); asistencia; material y sílabo. **En el celular:** alertas con texto fijo. Además, inicio de sesión con
  Clerk, auditoría y verificación pública mínima (`/verificar/{código}`, sin pantalla propia).
- **Simplificado:** pagos (Stripe en modo prueba), anuncios, alertas, constancias y exportaciones (ver abajo y la sección 3).
- **Fuera del MVP (futuro):** no se construye ahora y queda documentado para escalar. Panel de administración (alta y
  edición de la estructura académica), roles Coordinador/Director de escuela, Secretaría académica y Administrador,
  trámites, reportes, rectificación y retiro, matrícula extemporánea, corrección de notas tras el cierre del acta,
  habilitar una unidad vencida (administración), cambio de rol y ciclo de verano. También: número de matrículas por
  curso (cuántas veces se puede llevar), admisión, pagos y tesorería reales, becas, grados y títulos,
  convalidaciones, tutoría, prácticas, investigación, evaluación docente, integraciones reales, analítica avanzada,
  app móvil y LMS propio. Los roles Postulante, Tesorería, Tutor y Egresado
  también quedan fuera.

**Estáticos por ahora** (decidido por el director; no son pendientes). `Anuncio` y `Notificación` no tienen
módulo de backend, tabla ni endpoints propios; se reconsidera si dejan de serlo.
- **Anuncios y notificaciones:** textos fijos de ejemplo que pinta el front. No reaccionan a notas ni vencimientos
  reales, y «Mi último trámite» del inicio también es texto fijo; así se simplifican RF-43 y RF-44.

**Deudas y pagos** (RF-35): viven en la base (módulo `pagos`) y el estudiante paga con Stripe en **modo prueba**; las
emite y pone los conceptos el seed (10 de 90 deben, entre ellos Alejandra Quispe). No hay pantallas para emitirlas,
excepción autorizada (regla 3), reembolsos, conciliación, comprobantes, correos ni Stripe en modo real.

## 2. Roles

| Rol | Responsabilidades | Alcance |
|---|---|---|
| Estudiante | espacio de trabajo; matrícula y constancia; deudas y pago en línea; mis cursos, horario, sílabo y material; calificaciones y asistencia; plan académico, orden de mérito y reconocimiento | incluido |
| Docente | espacio de trabajo; sus secciones y alumnos; horario; notas (fórmula editable, publicación por unidad); asistencia; material y sílabo | incluido |
| Coordinador / Director de escuela | planes, programación, aprobación de actas, reportes de su escuela | futuro |
| Secretaría académica | calendario, apertura y cierre de matrícula, trámites y constancias | futuro |
| Administrador | usuarios, roles, parámetros y auditoría | futuro |

Los roles viven en `rol` y `usuario_rol`, y uno nuevo es una fila más. Un usuario puede tener varios (RF-03), salvo
estudiante y docente a la vez (regla 9). Cambiar de rol en la interfaz es futuro. El seed carga los datos.

## 3. Requisitos funcionales

Alcance entre paréntesis: Incluido, Simplificado o Fuera del MVP (futuro). Los números no se reutilizan: los specs
citan RF-xx. Sin panel, RF-06 a RF-12 son datos que carga el seed, sin pantallas para editarlos.

**Usuarios y seguridad (incluido)**
- RF-01 Autenticación y recuperación de acceso con Clerk, por invitación y con correos `@unac.edu.pe`; el backend no guarda contraseñas.
- RF-02 Control de acceso por rol y por organización (facultad, escuela, sede), y por pertenencia: cada estudiante ve lo suyo; cada docente, sus secciones.
- RF-04 Auditoría de acciones sensibles (quién, cuándo, qué cambió).

**Estructura académica (incluido, datos del seed)**
- RF-06 Planes de estudio versionados, con vigencia y varios planes activos a la vez.
- RF-07 Cursos: ciclo, créditos, condición (obligatorio o electivo), tipo de hora, horas de teoría, práctica y laboratorio.
- RF-08 Prerrequisitos y correquisitos.
- RF-09 Créditos electivos requeridos por plan.
- RF-10 Calendario académico por periodo (matrícula, clases, evaluaciones, fin de cada unidad; el de la U4 cierra las actas).

**Programación académica (incluido, datos del seed)**
- RF-11 Secciones y grupos (teoría, práctica, laboratorio) con cupo máximo.
- RF-12 Docentes, aulas y horarios, sin cruces de docente, aula ni grupo (los evita el seed; regla 5).
- RF-13 (simplificado) Horario propio del estudiante y del docente, que se imprime y se baja en Excel, sin filtros por organización ni sede.

**Matrícula (incluido)**
- RF-16 Matrícula en línea con validación de prerrequisitos y correquisitos, cruce de horarios, cupos por sección y grupo, máximo de créditos y deuda pendiente.
- RF-19 Constancia de matrícula imprimible, con código QR de verificación.
- RF-20 (simplificado) La matrícula es un documento con estados: borrador y completado.

**Evaluación (incluido)**
- RF-21 Estructura de evaluación por sección (unidades, pesos, criterios); la fórmula la edita el docente.
- RF-22 Registro de notas por el docente y promedios automáticos; solo el docente las publica, por unidad. Si el
  plazo vence sin publicar, el alumno ve esas notas en blanco.
- RF-23 (simplificado) El acta se cierra sola al vencer el plazo de la Unidad 4, sin aprobación de coordinación; después, las notas no se cambian desde la app.
- RF-24 Consulta de notas del estudiante, con promedio ponderado y acumulado.
- RF-25 Orden de mérito.

**Asistencia y expediente (incluido, sin convalidaciones)**
- RF-26 Asistencia por sesión.
- RF-27 Alertas por inasistencias e inhabilitación según reglamento.
- RF-28 Historial académico completo.
- RF-29 Avance curricular: aprobados, pendientes, créditos acumulados y electivos.

**Documentos y pagos (simplificado)**
- RF-32 (simplificado) Constancia de matrícula en PDF con QR verificable y reconocimiento de mérito en PDF sin QR, sin certificados.
- RF-35 Indicador de deuda del estudiante y bloqueo de matrícula por deuda; el pago es con Stripe en modo prueba (sección 7).

**Docentes (incluido, sin evaluación docente)**
- RF-37 Carga académica, horario y sílabos por curso.
- RF-38 Materiales y enlace de clase virtual.

**Comunicación y exportación (simplificado)**
- RF-43 Anuncios académicos y banners: textos fijos de ejemplo.
- RF-44 Alertas y notificaciones dentro de la intranet: textos fijos de ejemplo.
- RF-45 Accesos directos a servicios externos (aula virtual, encuestas, asistente virtual).
- RF-47 (simplificado) Excel de horario y notas; el resto se imprime desde el navegador.

**Fuera del MVP (futuro):** no se construye ahora y queda documentado para escalar.
- RF-03 Varios roles por usuario, con cambio entre ellos en la interfaz. El modelo ya admite varios roles (`usuario_rol`); sin roles distintos de estudiante y docente (regla 9), no hay nada que cambiar.
- RF-05 Alta y edición de facultades, escuelas, carreras y sedes. Sin panel de administración, esos datos los carga el seed.
- RF-17 Tipos de matrícula: regular y extemporánea. En el MVP solo hay matrícula regular.
- RF-18 Rectificación y retiro de cursos, con estado y trazabilidad (la reserva de matrícula queda fuera). En el MVP una matrícula completada no cambia.
- RF-22 (parte) Habilitar una unidad vencida (administración), p. ej., para publicar las notas que quedaron en blanco. Necesita el rol de administración, que es futuro.
- RF-23 (parte) Corrección de notas tras el cierre del acta, con autorización y auditoría. Necesita un rol que autorice, y ese rol es futuro.
- RF-31 Solicitudes en línea (constancias, certificados, retiros) con seguimiento por estados. Sin personal que las atienda, no hay trámites en el MVP.
- RF-46 Reportes básicos de matrícula, rendimiento y carga docente. Sin coordinación ni administración, nadie los pide.
- RF-14 postulantes y admisión; RF-15 expediente automático del ingresante (los estudiantes ya existen como datos ficticios); RF-30 convalidaciones; RF-33 grados y títulos; RF-34 conceptos de pago, becas y descuentos; RF-36 conciliación con bancos; RF-39 evaluación docente; RF-40 tutoría; RF-41 prácticas preprofesionales; RF-42 investigación y repositorio; RF-48 reportes para entes reguladores.

## 4. Reglas de negocio

Valores decididos por el director, con la UNAC como referencia. El periodo dura **16 semanas** y se divide en
**4 unidades de 4 semanas**.

1. Sin prerrequisitos aprobados no hay matrícula en el curso.
2. El total de créditos matriculados no supera el máximo del periodo: **22 créditos** (`periodo.max_creditos`, que
   carga el seed).
3. No hay matrícula con deuda pendiente, salvo excepción autorizada (futuro). Debe quien tiene una deuda sin un pago `succeeded`.
4. Una sección no supera su cupo; los grupos tienen cupo propio.
5. Sin cruces de horario del estudiante, del docente ni del aula. La app valida solo los del estudiante; los del docente y del aula los evita el seed, porque sin panel nadie crea horarios.
6. Tras el cierre del acta, las notas no se cambian desde la app; la corrección con autorización y auditoría es futura.
7. El estudiante se rige por el plan de su ingreso, salvo cambio en el seed.
8. La inhabilitación por inasistencia aplica al llegar al **30 %** de **todas las sesiones programadas** del curso
   para ese alumno en el periodo (teoría de su sección y práctica o laboratorio de su grupo), no solo las dictadas.
   Las faltas justificadas (J) no cuentan para ese porcentaje; las tardanzas (T) no equivalen a faltas y solo se
   registran.
   En el código, **inhabilitado** = `faltas × 10 ≥ programadas × 3` (enteros, sin redondeo): el `porcentaje`
   redondeado no sirve, porque 69,6 % de asistencia saldría 70 %. Solo informa (`inhabilitado` por alumno): no
   bloquea marcar ni guardar.
9. En el MVP una persona es estudiante o docente, nunca ambos; los roles futuros (coordinador, administrador…) no
   cuentan: un docente podría tenerlos. Al verificar permisos, el rol `estudiante` o `docente` de `usuario_rol` solo
   vale si existe su fila en la tabla `estudiante` o `docente`; si no, `403`. A futuro la regla puede levantarse (p. ej.,
   un egresado que enseña): `estudiante` y `docente` ya son subtipos en tablas separadas, así que bastaría quitar la
   regla y su prueba.
10. Las notas van de **0 a 20** y la aprobatoria es **11**. El promedio final es **ponderado con los pesos de la
    fórmula**, `Σ(peso·nota) / Σ(peso)`, donde el divisor es el peso de **todas** las evaluaciones del curso, y **entero
    con redondeo «mitad hacia arriba»: 10,5 sube a 11**. **Lo que falta cuenta 0** desde el inicio: un 15 en una
    evaluación de 20 % da 3, y otro 15 en otra de 20 %, 6. Cada nota registrada cuenta, aunque su unidad esté
    incompleta; la unidad que quedó en blanco (no publicada al vencer su plazo) **cuenta como 0**, con su peso. Sin
    ninguna nota, unidad vencida ni unidad publicada no hay promedio. Ej. con 4 × 25 %: U1 14, U2 12, U3 15, U4 en
    blanco → (14+12+15+0)/4 = 10,25 → 10, desaprobado. Con 15/35/15/35 % y notas 14, 8, 14, 14 → 11,9 → 12. El acta se
    cierra igual al vencer la U4.
11. La **unidad vigente** se define **por calendario**: es la de menor número cuya **fecha límite** aún no venció, la
    que corresponde a las semanas en curso (U1: 1–4, U2: 5–8, U3: 9–12, U4: 13–16). La fecha límite de cada unidad es
    el último día de sus semanas (`fin_unidad` del calendario académico: semana 4, 8, 12 y 16; la de la U4 es el 18 de
    dic en el lienzo): ese día aún se edita y la unidad vence al terminarlo. En el MVP el seed carga esas fechas en el
    calendario (`evento_calendario`); a futuro las pondrá la administración (rol futuro).
    - **Solo la vigente se edita y se publica.** Las anteriores están vencidas y bloqueadas; las siguientes todavía no
      les toca.
    - **Publicar no cambia cuál es la vigente.** El docente puede publicar antes del plazo, pero eso solo hace visibles
      las notas al alumno y deja la unidad sin edición (lo publicado no cambia, 6.1): no adelanta la siguiente, que se
      abre cuando le toca por calendario. Entre publicar y la fecha límite no hay nada editable.
    - Se puede publicar con notas faltantes (el front pide confirmación): las faltantes quedan en blanco y **cuentan 0**
      en el promedio (regla 10), igual que una unidad vencida.
    - **No hay publicación automática.** Si el plazo vence sin publicar, la unidad queda **bloqueada** y en blanco
      (cuenta 0); el docente lo resuelve con la administración (habilitar una unidad vencida es futuro).
    - Solo el docente publica. Toda evaluación pertenece a una unidad: el examen parcial (EP) a la U2 y el examen final
      (EF) a la U4, para que los gobierne la misma regla. El acta se cierra al vencer la fecha límite de la Unidad 4
      (RF-23, regla 6); la corrección autorizada tras el bloqueo sigue siendo futuro.

## 5. Entidades

Columnas, tipos y relaciones: [MODELO-DATOS.md](MODELO-DATOS.md), la única fuente del modelo de datos.

`Organización` · `Sede` · `Carrera` · `PlanDeEstudios` · `Curso` · `Prerrequisito` · `Equivalencia` · `Periodo` ·
`EventoCalendario` · `Sección` · `Grupo` · `Horario` · `Aula` · `TemaSemana` · `Material` · `Persona` · `Docente` ·
`Estudiante` · `Matrícula` · `DetalleMatrícula` · `DetalleMatrículaGrupo` · `Unidad` · `Evaluación` · `Calificación` ·
`Asistencia` · `Acta` · `Documento` · `Usuario` · `Rol` · `UsuarioRol` · `Auditoría`.

Pagos: `ConceptoPago` · `Deuda` · `Pago`.

`Anuncio` y `Notificación` son estáticos (sección 1): no se guardan. Módulos: [ARCHITECTURE.md](ARCHITECTURE.md).

## 6. No funcionales y escala

| Categoría | Requisito |
|---|---|
| Rendimiento y disponibilidad | unos 100 usuarios concurrentes, con picos en la matrícula y el cierre de actas; pruebas de carga básicas; la arquitectura no debe impedir escalar |
| Seguridad y privacidad | acceso por rol, validación de entradas en el backend, auditoría; sin contraseñas propias (Clerk); datos ficticios salvo los estudiantes invitados, cuyo borrado es en Neon, Clerk y Stripe (regla de datos, §1), con diseño apto para la normativa de datos personales |
| Usabilidad y localización | responsive y accesible (WCAG), primero para celular; interfaz en español, fechas y formatos locales |
| Escalabilidad y mantenibilidad | varias facultades, escuelas y sedes; reglas de negocio centralizadas en los servicios y configurables |
| Interoperabilidad y trazabilidad | API documentada (OpenAPI); auditoría de notas y matrícula |

## 7. Flujos

**Inicio de sesión (Clerk)**
1. El director crea el usuario en Clerk (correo `@unac.edu.pe`, nombres y apellidos) y le escribe `{"rol": "estudiante"}` o
   `{"rol": "docente"}` en la metadata pública. Las cuentas del seed ya existen en la BD (`app.seed.clerk`, con `external_id`).
2. Entra en el front, sin invitación, con Google o con correo y contraseña (las del seed, también con su código de 10 o
   6 dígitos). Son los flujos de Clerk (incluida la recuperación de acceso, RF-01).
3. El front envía el token de sesión en `Authorization: Bearer`; el backend lo verifica. En el primer ingreso de quien no
   tiene `external_id`, `GET /yo` crea la persona, su subtipo y su cuenta (estudiante sin matrícula y con la deuda de 120 del
   derecho de matrícula, que vence al cerrar el plazo o, si ya pasó, 7 días después del alta; docente sin secciones). El
   estudiante ingresa en el **periodo según la fecha**: el que está en curso y, en vacaciones, el siguiente (diciembre 2026
   → 2026B; abril 2027 → 2027A). Así su primer ciclo es el 1 y su código empieza por el año de ese periodo. Sin límite de
   semanas: quien entra tarde tiene 0 en las unidades ya vencidas y las sesiones pasadas no le cuentan como falta.
   Sin `rol` válido, correo verificado `@unac.edu.pe` o con un correo que ya es de otra persona, `403`; sin periodo de matrícula, `503` solo para el estudiante.
   Con la deuda, arma el borrador pero no completa la matrícula (regla 3) hasta que pague (RF-16, RF-35).
4. Con `external_id` o `sub` busca a la persona y sus roles en la BD, y decide qué puede hacer. El rol `estudiante` o `docente` solo vale si existe su fila en `estudiante` o `docente`;
   si no, `403` (regla 9); si el token trae `rol`, debe coincidir con el de la BD.

**Matrícula (RF-16, RF-20)**
1. El estudiante arma su matrícula (borrador) eligiendo secciones; es regular (RF-17 es futuro). El **nuevo** (sin
   ninguna matrícula `completado`; un borrador no cuenta) matricula el periodo en curso o, en vacaciones, el siguiente; los
   demás, el primer periodo que empieza después de hoy. El plazo (evento `matricula`) solo se muestra y no bloquea, aunque
   ya haya pasado (P3). **Congelada:**
   mientras algún periodo ya empezado con matrícula `completado` siga sin publicar (no venció la fecha límite de la U4,
   regla 11), no se matricula el siguiente: `GET /api/v1/matricula` devuelve esa matrícula completada, solo lectura (solo
   sus cursos, cada uno con su sección y su grupo) y `habilita_desde` = el día siguiente a esa fecha; si no, `habilita_desde`
   es nulo. Si no hay periodo siguiente, igual responde `200`. Un borrador del siguiente periodo no se ve hasta entonces. Solo
   se listan, por ciclo y código, los cursos que puede matricular: sin aprobar, con todos sus prerrequisitos
   aprobados, de su ciclo de matrícula o anterior (o electivos de cualquier ciclo) y con al menos una sección en el
   periodo; aprobado = nota final ≥ 11 publicada (regla 10, la misma de Plan académico: un curso en curso o desaprobado
   no cuenta, no habilita a sus dependientes y el desaprobado se vuelve a ofrecer), y ciclo de matrícula = periodos desde su
   ingreso, más uno. Cada sección y cada grupo muestran sus cupos libres y su cupo («libres/cupo»); ocupa un lugar
   cualquier matrícula del periodo, borrador o completada. El estudiante elige la sección y, si la sección tiene
   grupos de laboratorio o práctica, uno de ellos; se guarda solo ese grupo. Cada cambio guarda la lista completa de
   pares sección y grupo (`PUT /api/v1/matricula`), que valida la forma (secciones ofertadas a cursos listados, una
   por curso, grupo de su sección, obligatorio si la sección tiene grupos, y matrícula en borrador) y el cupo. Un
   borrador reserva cupo de su sección y de su grupo: el `PUT` bloquea la matrícula y las secciones que entran o
   cambian de grupo (`SELECT … FOR UPDATE`; el cupo de la sección solo se cuenta en las que entran), cuenta los ocupados y responde `409` si la sección o el grupo está lleno, así dos a la vez no
   pasan el cupo; si dos matrículas nuevas chocan en el `UNIQUE`, también `409`.
2. La validación viaja con la matrícula, en `validacion` y `max_creditos` de cada `GET` y `PUT`: créditos de los
   cursos elegidos, cruces (bloques de la sección y solo del grupo elegido que se pisan), cursos elegidos sin cupo
   (más ocupados que cupo) y correquisitos que faltan (regla 1; los prerrequisitos ya los cumple la lista). Las listas
   vacías significan que la regla se cumple.
3. `POST /api/v1/matricula/completar` («Matricular») bloquea la matrícula, revisa otra vez la forma, esa validación y
   la deuda pendiente (3, calculada de sus deudas y pagos), y los créditos (2: al menos un curso y no pasar el máximo).
   Si algo falla, `422` con todos los motivos; si no, la matrícula queda `completado`, con `completada_en` y una fila
   de auditoría. El plazo no bloquea.
   **Bloqueo:** una vez matriculado, la matrícula queda guardada y bloqueada para ese estudiante y periodo: no se
   cambia ni se vuelve a matricular (RF-18 es futuro). El `PUT` y otro `POST` responden `409`; también `409` si está
   congelada, antes de cualquier otra revisión («Aún no puedes matricularte en el siguiente periodo: tu matrícula 2026B
   sigue en curso. Se habilita el 19/12/2026, cuando se cierren las actas.»).
4. Futuro (RF-18): rectificar o retirar cursos la pasa a `rectificado` con trazabilidad; `anulado` la deja sin efecto.

**Espacio de trabajo del estudiante (RF-12, RF-20, RF-43, RF-45)**
1. `GET /api/v1/estudiante/inicio` (solo estudiante) arma en una llamada lo real de la portada: `fecha` (`hoy()`) y
   `hora` (hora de Lima de `ahora()`), el `periodo` en curso (`inicio <= hoy() <= fin`), las `clases` de hoy, su
   `matricula` en ese periodo, la `deuda_pendiente` (calculada de sus deudas y pagos, sin monto) y `siguiente` (el periodo
   que se matricula según el punto 1 de «Matrícula», que para el nuevo puede ser el que está en curso, con su plazo y el
   estado de su matrícula en él, o `null` si no empezó).
2. Las clases salen solo de una matrícula `completado` del periodo en curso: un borrador, o ninguna matrícula, no da
   horario. Son los horarios de sus secciones y de los grupos guardados en `detalle_matricula_grupo` con
   `dia = hoy().isoweekday()` (1 = lunes), por hora de inicio. El `estado` de cada clase lo calcula el back con la hora
   de `ahora()`: `terminada` si `fin <= hora`, `ahora` si `inicio <= hora < fin` y, si no, `pendiente`; el front no usa su reloj.
3. Sin periodo en curso (vacaciones) responde `200` con `periodo`, `matricula` y `clases` vacíos; `siguiente` sigue.
4. Los anuncios (RF-43), los accesos directos (RF-45) y «Mi último trámite» son texto fijo del front: no pasan por el endpoint.

**Espacio de trabajo del docente (RF-10, RF-37, RF-43)**
1. `GET /api/v1/docente/inicio` (solo docente; ve solo sus secciones, las de `seccion.docente_id` = su persona) arma en
   una llamada la portada: `fecha` (`hoy()`), `hora` (de `ahora()`), el `periodo` en curso, sus `secciones`, sus `clases`
   de hoy y el `calendario`.
2. `secciones`: las del docente en el periodo en curso, una por curso y sección (`id`, `curso_codigo`, `curso_nombre`,
   `seccion`, `enlace_clase`, `bloques`), por nombre de curso y código. `enlace_clase` es el aula virtual de la sección
   (`null` si no tiene). `bloques` son los horarios de la sección y de los de sus grupos, por día (1 = lunes) e inicio, cada uno
   con `tipo` (T, P o L), `dia`, `inicio`, `fin`, `aula` y `grupo` (el código del grupo, p. ej. `90G`; `null` en los de la
   sección). La pantalla «Programación Horaria» del docente (5.3) se arma con esto y con `GET /api/v1/docente/secciones`.
3. `clases`: los horarios de esas secciones y grupos con `dia = hoy().isoweekday()`, por hora de inicio, con la forma y el
   `estado` (`terminada`, `ahora`, `pendiente`) de las clases del estudiante: lo calcula el back con `ahora()`.
4. `calendario`: todos los eventos del periodo, por fecha de inicio, con su `estado` según `hoy()`: `pasado` (`fin < hoy`),
   `en_curso` (`inicio <= hoy <= fin`) o `proximo`.
5. Sin periodo en curso (vacaciones) responde `200` con `periodo` en `null` y las tres listas vacías.
6. Los anuncios (RF-43) son texto fijo del front. Alumnos, notas y asistencia por sección son de otras pantallas.

**Mis Cursos (RF-12, RF-38)**
1. `GET /api/v1/estudiante/cursos` (solo estudiante, sin parámetros: el alumno sale del token) entrega en una llamada
   el periodo actual y los pasados en que tiene una matrícula `completado`, del más nuevo al más viejo. No salen un
   borrador ni un periodo que aún no empieza (`inicio > hoy`), aunque su matrícula esté completada. Sin ninguno,
   `200` con `periodos: []`.
2. Cada periodo trae `codigo`, `inicio`, `fin` y su `estado`, que calcula el back con `hoy()`: `finalizado` si
   `fin < hoy` y, si no, `en_curso`.
3. Sus cursos van por código, con nombre, sección, docente («Ing. Rosa Huamaní»: grado, nombres y apellido paterno),
   `enlace_clase` (o `null`) y el horario de la semana, por día y hora: los bloques de la sección y los de su grupo,
   cada uno con su aula y, si es del grupo, su código.
4. El desplegable de periodo solo filtra en el front.

**Programación Horaria (RF-12, RF-13, RF-47)**
1. La pantalla muestra solo el periodo en curso, sin selector: el horario sale de `GET /api/v1/estudiante/cursos`
   (el periodo `en_curso`) y la fecha y hora para «Ahora» y «Terminada», de `GET /api/v1/estudiante/inicio`. Sin
   periodo en curso o sin matrícula completada en él: «No tienes clases en este periodo.».
2. `GET /api/v1/estudiante/horario/excel` (solo estudiante, sin parámetros) entrega `Horario_{periodo}.xlsx`: una hoja
   «Horario» con una fila por clase, por día y hora, y las columnas Día, Inicio, Fin, Código, Curso, Sección, Grupo,
   Tipo (Teoría, Práctica o Laboratorio), Aula y Docente. Sin matrícula completada en un periodo en curso, `404`
   «No tienes clases en este periodo.».
3. Imprimir (o guardar como PDF) es la impresión del navegador: no pasa por el backend.

**Material de clase del docente (RF-37, RF-38)**
1. `GET /api/v1/docente/material` (solo docente, sin parámetros: el docente sale del token) entrega en una llamada sus
   secciones del periodo en curso, por código de curso y de sección, cada una con su sílabo (o `null`), las 4 unidades
   (número y nombre; «Unidad N» si la sección no los nombró) y las 16 semanas (`desde` el lunes, `hasta` el sábado,
   tema o `null` y material). `semana_actual` la calcula el back con `hoy()` (`null` fuera de 1 a 16). Sin periodo en
   curso: `200` con `periodo: null` y `secciones: []`. El selector de sección solo filtra en el front.
2. Escribe en cualquier sección propia (el filtro por periodo es solo de la lectura); si la sección o el material no
   existe o es ajeno, `403` sin decir cuál. `POST /api/v1/secciones/{id}/material` sube un archivo (PDF, PPTX, DOCX, XLSX
   o ZIP, de hasta 10 MB) o el sílabo (solo PDF); `POST /api/v1/secciones/{id}/material/enlaces` (JSON) agrega un enlace
   o una grabación (`http(s)://` con punto), sin archivo. Dos materiales de una sección no repiten título en la misma
   semana (`409`).
3. **El sílabo es uno por sección y se reemplaza**: el `POST` del sílabo, si ya hay uno, sube el nuevo, actualiza la fila
   (mismo `id`, auditoría `actualizar`) y borra el archivo anterior de Cloudinary; si ese borrado falla, el `public_id`
   queda en el log. El sílabo no se renombra ni se quita (`422`).
4. `PATCH /api/v1/material/{id}` cambia solo el título (auditoría `actualizar`) y `DELETE /api/v1/material/{id}` quita un
   material: primero la fila (auditoría `eliminar`) y después, si era un archivo, el de Cloudinary.
5. Las consultas viven en `programacion` (`secciones_del_docente`, `temas_de_secciones`, `material_de_secciones`);
   `evaluacion.service.material_del_docente` lo ensambla porque necesita los nombres de unidad y `programacion` no puede
   importar `evaluacion`.
6. `uv run python -m app.seed.cloudinary` sube un PDF ficticio como sílabo de las tres secciones del lienzo (las del
   Dr. Villanueva) y salta las que ya lo tienen; hay que repetirlo tras cada `app.seed`.

**Sílabo y material del estudiante (RF-37, RF-38, RF-02)**
1. `GET /api/v1/estudiante/material` (solo estudiante, sin parámetros: el alumno sale del token) entrega las secciones de
   su matrícula `completado` del periodo en curso, por código de curso, cada una con su docente («Dr. Jorge Villanueva») y
   lo mismo que ve el docente: sílabo (o `null`), 4 unidades y 16 semanas con tema y material. Solo lectura.
2. Sin periodo en curso: `200` con `periodo: null` y `secciones: []`. Con periodo pero sin matrícula completada en él
   (un borrador no cuenta): `periodo` con datos y `secciones: []`.
3. `evaluacion.service.material_del_estudiante` lo ensambla con las secciones que le da
   `matricula.service.secciones_matriculadas`. Las URL de archivos y sílabo van firmadas y no vencen.

**Secciones y alumnos del docente (RF-24, RF-26, RF-37)**
1. `GET /api/v1/docente/secciones` (solo docente) lista sus secciones del periodo en curso, por código de curso y de
   sección, con los alumnos (matrículas `completado`) y los días de clase (1 = lunes; cuentan los horarios de la sección
   y los de sus grupos). Sin periodo en curso: `200` con `periodo: null` y `secciones: []`.
2. `GET /api/v1/secciones/{seccion_id}/alumnos` entrega los alumnos de **una** sección suya (de cualquier periodo; si no
   existe o es ajena, `403` sin decir cuál; un id que no es entero entre 1 y 2^63 - 1, `422`) por apellidos, con las notas de las 4 unidades, el promedio, las faltas, el %
   de asistencia y el resumen de la sección. Es solo lectura: no se audita ni se crea ninguna tabla.
3. **Alumno** = detalle de una matrícula `completado` de la sección; un borrador reserva cupo pero no cuenta (§7, matrícula).
4. **Nota de unidad** = `Σ(peso·nota) / Σ(peso)` de sus evaluaciones, o `null` si falta alguna. Una unidad **vencida**
   (`fin_unidad` anterior a hoy) con alguna evaluación sin publicar queda en blanco y **cuenta 0** (reglas 10 y 11); la
   unidad vigente muestra y cuenta su nota aunque no esté publicada, porque es el registro del docente. Una unidad
   **publicada** con notas faltantes sigue en blanco, pero cuenta con 0 solo en las evaluaciones que faltan.
5. **Promedio** = `Σ(peso·nota) / Σ(peso de todas las evaluaciones de la sección)` (regla 10): suman las notas
   registradas, también las de una unidad incompleta, y lo que falta vale 0; una unidad vencida en blanco aporta 0.
   Sin redondeos intermedios y entero con la mitad hacia arriba; `null` si no hay ninguna nota, unidad vencida ni unidad
   publicada. `promedio_parcial` del resumen es la media de los promedios de la sección, con un decimal.
6. **Faltas** = marcas `F`; `J` no cuenta y `T` no es falta. **Asistencia %** = `100 − faltas / programadas`, entero con la
   mitad hacia arriba; las programadas de un alumno son 16 × (bloques de su sección + bloques de su grupo), no solo las
   dictadas (regla 8). Del resumen, «clases registradas» son los `(horario, semana)` con al menos una marca y las
   programadas suman 16 × los bloques de la sección y de todos sus grupos.
7. La nota la calcula `evaluacion` y las faltas `asistencia`; no se importan entre sí, así que el router
   (`app/api/docente.py`) las une por `detalle_id`.

**Fórmula de calificación (RF-21)**
1. `GET /api/v1/secciones/{seccion_id}/formula` (solo docente, sección suya; si no existe o es ajena, `403`) devuelve las
   evaluaciones con su peso, unidad y si están bloqueadas, y las `disponibles` para agregar.
2. El catálogo es fijo: P1U1 a P1U4 (obligatorias, una por unidad), EP (U2), y EF, IF «Investigación formativa» y RS
   «Responsabilidad social» (U4). El docente no crea evaluaciones, no las cambia de unidad ni renombra unidades.
3. `PUT` en la misma ruta recibe la lista completa `{"evaluaciones": [{"codigo": "P1U4", "peso": 15}, …]}`; nombre y
   unidad los pone el backend. `422` si los pesos no suman 100, alguno sale de 1 a 100, hay un código desconocido o
   repetido o falta una obligatoria.
4. **Bloqueo por unidad:** una unidad está cerrada si venció su fecha límite (regla 11) o tiene alguna evaluación
   publicada. En ella no se cambian pesos ni se agrega o quita (`409`). Tampoco se quita una evaluación que ya tiene
   notas (`409`). Sin unidades abiertas, o en una sección sin evaluaciones (periodo futuro), toda la fórmula sale
   `bloqueada`.
5. Cada guardado es una transacción (bloquea las filas `unidad` de la sección con `FOR UPDATE`) y deja una entrada de
   auditoría `actualizar` en `seccion`, con la fórmula antes y después (RF-04). Si algo falla, nada cambia.

**Registro de notas (RF-22, RF-47)**
1. `GET /api/v1/secciones/{seccion_id}/notas` (solo docente, sección suya; si no existe o es ajena, `403`) devuelve las
   evaluaciones de la fórmula con su peso y si son `editable`, `acta_cerrada`, el estado de las 4 unidades (fecha límite,
   `publicada`, `publicada_en`, `vencida`, `notas_faltantes`), el resumen (alumnos, notas `registradas` y `esperadas` de las evaluaciones editables) y, por alumno, su nota
   en cada evaluación (`null` = sin nota) y su `prom_final` (regla 10, el mismo cálculo de «Secciones y alumnos»).
2. `PUT` en la misma ruta recibe solo las celdas cambiadas, `{"notas": [{"detalle_id", "codigo", "nota"}]}`; `nota` vacía
   (`null`) borra la nota, no la deja en 0. Devuelve lo mismo que el `GET`.
3. **Valor:** de 0 a 20 con hasta 2 decimales; si no, `422` «La nota debe ser de 0 a 20, con hasta 2 decimales.». También
   `422` si la evaluación no está en la fórmula, el `detalle_id` no es de un alumno con matrícula `completado` de esa
   sección o una celda se repite.
4. **Solo la unidad vigente por calendario** (regla 11) es `editable`, y mientras no esté publicada: editar otra celda
   responde `409` «Solo se editan las notas de la unidad vigente si no está publicada.». Publicada la vigente, o vencida
   la U4 (cierre del acta, regla 6), nada es editable. La fórmula (6.1) usa otra definición, la de unidad «cerrada»
   (vencida o publicada), porque sus unidades futuras sí se pueden configurar.
5. **Todo o nada:** una transacción que bloquea las filas `unidad` de la sección con `FOR UPDATE`. Con una celda inválida o
   bloqueada no se guarda ninguna. Un guardado sin cambios reales no escribe ni audita.
6. **Auditoría (RF-04):** una entrada `actualizar` en `seccion` por guardado, con las celdas cambiadas antes y después
   (`{detalle_id, codigo, nota}`, la nota como texto). Va con `tabla = "seccion"` (el registro auditado es la sección, no
   `calificacion`): igual la fórmula y, en la 6.3, la publicación.
7. `GET /api/v1/secciones/{seccion_id}/notas/excel` (RF-47) entrega el `.xlsx` con `N.º`, `Código`, `Apellidos y nombres`,
   una columna por evaluación (`P1U4 (25 %)`) y `PROM FINAL`; las notas van como números. Nombre
   `Notas_{curso}_{sección}.xlsx`. El front no recalcula el promedio.

**Publicar unidad y cierre del acta (RF-22, RF-23)**
1. `POST /api/v1/secciones/{seccion_id}/unidades/{numero}/publicar` (solo docente, sección suya; `numero` de 1 a 4, si no `422`)
   pone `publicada_en` en todas las evaluaciones de la unidad y devuelve el mismo cuerpo que `GET …/notas`. Sin cuerpo. No se
   puede deshacer desde la app (despublicar y habilitar una unidad vencida son futuros).
2. Solo se publica la **unidad vigente por calendario** (regla 11), y **se puede publicar con notas faltantes**: quedan en
   blanco y cuentan 0 en el promedio (regla 10). `GET …/notas` expone cuántas faltan en `unidades[].notas_faltantes` (celdas
   alumno por evaluación sin nota) para que el front pida confirmación; el backend solo valida. `409` con texto: «La unidad
   no tiene evaluaciones.», «La unidad ya está publicada.», «La unidad venció: ya no se puede publicar.», «Solo se puede
   publicar la unidad vigente.» o «La sección no tiene alumnos.».
3. Una transacción que bloquea las filas `unidad` de la sección con `FOR UPDATE` (como el guardado de notas): una publicación y un
   guardado no se cruzan. Deja una entrada `actualizar` en `seccion` con `cambios.publicacion = {antes: null, despues: {unidad,
   evaluaciones}}`.
4. Tras publicar, la unidad queda cerrada: no admite notas ni cambios de peso en la fórmula (`409`) y la fórmula sale `bloqueada`
   si no queda ninguna unidad abierta. **No pasa a ser editable la siguiente:** la vigente sigue siendo la misma hasta su
   fecha límite (regla 11). Lo que el alumno ve está en el flujo «Calificaciones del estudiante (RF-24)».
5. **Acta (regla 6):** existe si y solo si venció la fecha límite de la U4 de una sección con evaluaciones. Se crea con
   `cerrada_en` = ese día a las 23:59 de Lima y `cerrada_por` nulo (cierre automático), más una entrada `crear` en `acta` con
   `usuario_id` nulo. Sin planificador es **perezosa e idempotente**: la API la cierra al arrancar (todas las vencidas) y al leer o
   escribir las notas de una sección; las tarjetas 8.1 y 9.x deben llamar `cerrar_actas_vencidas` o derivarla del calendario. Con el acta cerrada, `acta_cerrada` es `true` y nada se edita ni se publica.
6. Las calificaciones del estudiante (8.1) derivan el acta del calendario: no llaman `cerrar_actas_vencidas`.

**Orden de mérito (RF-25)**
1. `GET /api/v1/estudiante/merito` (solo estudiante) devuelve `{promedio_acumulado, periodos: [{periodo, ciclo, merito}]}` con
   los periodos ya empezados de su matrícula `completado`, del más nuevo al más viejo (el borrador no sale). `merito` es
   `{puesto, total, promedio, ciclo, empate}` o `null` si el periodo está en curso. Se calcula al pedirlo y no se guarda.
2. **Publicado:** el periodo cuya fecha límite de la U4 ya venció (regla 11, como el acta). Antes no hay puesto.
3. **Promedio ponderado del periodo** = `Σ(nota final del curso × créditos) / Σ(créditos)`, a 2 decimales (mitad hacia
   arriba). La nota final es el promedio entero de la regla 10 (unidad en blanco = 0); un curso sin evaluaciones no cuenta.
4. **Grupo de comparación:** quienes tienen matrícula `completado` en el mismo periodo y el mismo `matricula.ciclo` (la carrera
   es una sola en el MVP); `total` es cuántos tienen promedio.
5. **Empate:** el mismo promedio a 2 decimales da el mismo `puesto` y el siguiente salta (1, 1, 3); `empate` es `true` para los
   empatados. El podio (`puesto ≤ 3`) lo decide el front con ese número.
6. **Promedio acumulado** = la misma fórmula sobre todos los cursos de los periodos publicados; `null` si no hay ninguno.
7. **Contrato para la 9.3 (reconocimiento):** `evaluacion.merito.merito_de(session, persona_id, periodo_id) -> Merito | None`
   (`None` si el periodo no está publicado o el alumno no tiene matrícula completada ni notas en él). Solo lee: sin commit ni
   auditoría.

**Plan académico (RF-28, RF-29)**
1. `GET /api/v1/estudiante/plan-academico` (solo estudiante) devuelve `PlanAcademico {estudiante, plan, planes, resumen, ciclos,
   cursos, equivalencias}` del plan del alumno. Todo se calcula al pedirlo: solo lee, sin `commit`, sin auditoría y sin crear
   actas (el acta se deriva del calendario, no se llama `cerrar_actas_vencidas`). Lo arma `evaluacion/avance.py`.
2. `estudiante {codigo, ingreso: "2024B", sede, ciclo_actual}` (`ciclo_actual` = ciclo de su matrícula `completado` en el periodo
   en curso, o `null`); `plan {nombre, resolucion, vigente_desde, estado}`; `planes[] {…, id, cursos, propio}` lista los planes de
   su carrera. Aquí `cursos[]` son los del plan del alumno; los de otro plan se piden aparte (punto 6).
3. **Estado de cada curso** (`cursos[]`, por ciclo y código): **aprobado** = nota final ≥ 11 (`NOTA_APROBATORIA`, regla 10) en una
   matrícula `completado` de un periodo **publicado** (venció la fecha límite de la U4, regla 11; una unidad vencida sin publicar
   cuenta 0); trae `nota` y `periodo`. **Cursando** = matrícula `completado` de un periodo ya empezado y no publicado; trae
   `periodo`. **Habilitado** = ni aprobado ni cursando y con todos sus prerrequisitos aprobados (uno cursando no habilita; los
   correquisitos se envían pero no bloquean). **Pendiente** = el resto. Una nota sin publicar nunca cuenta como aprobada; un
   curso desaprobado cuenta como no cursado (no hay estado «Desaprobado»); un borrador o un periodo futuro no cuentan.
   «Habilitado» no promete matrícula: esta exige además ciclo, oferta, cupo y deuda; Matrícula usa el mismo «aprobado».
4. `resumen {cursos_total, cursos_aprobados, creditos_total, creditos_aprobados, creditos_electivos_requeridos,
   creditos_electivos_aprobados, promedio_ponderado}`: cursos y créditos de los **obligatorios**; los créditos electivos van
   aparte (`plan_estudios.creditos_electivos` y los electivos aprobados). `promedio_ponderado` es el `promedio_acumulado` de
   `/estudiante/merito` (misma fórmula, `merito.ponderado`; incluye los cursos con promedio de los periodos publicados) o `null`.
   `ciclos[] {ciclo, cursos, creditos, aprobados, cursando, por_llevar}` cuenta todos los cursos del ciclo (electivos incluidos);
   `por_llevar` = habilitados + pendientes.
5. `equivalencias {plan, filas: [{codigo, equivalente: {codigo, nombre, creditos}|null, tipo: "directa"|"contenido"|null}]}`: una
   fila por curso del plan (sin equivalente, `null`); `null` entero si el plan no tiene filas en `equivalencia` (plan 2026).
   Sin equivalencias en cadena. El front arma «es requisito de» invirtiendo `requisitos`.
6. `GET /api/v1/estudiante/planes/{plan_id}` (solo estudiante) devuelve `{ciclos, cursos}` de un plan de la carrera de su ficha
   (el propio vale): los cursos sin `estado`, `nota` ni `periodo`, y `ciclos[]` con la forma del punto 4 y los conteos por estado
   en 0. Un plan de otra carrera o inexistente da `404`, sin distinguirlos. Solo lee.

**Calificaciones del estudiante (RF-24)**
1. `GET /api/v1/estudiante/calificaciones` (solo estudiante; el alumno sale del token) devuelve `{periodos: [{periodo, estado,
   cursos: [{codigo, nombre, seccion, docente, unidades, evaluaciones, promedio}]}]}` con los periodos ya empezados de su
   matrícula `completado`, del más nuevo al más viejo (borrador y periodo futuro no salen); `evaluaciones` son los pesos de la
   fórmula. Solo lee: **sin `commit`, sin `cerrar_actas_vencidas` y sin crear actas**; el acta se deriva del calendario.
2. **Unidad publicada** = alguna de sus evaluaciones tiene `publicada_en`. `nota` solo se llena si está publicada: la que el
   docente escribió en la unidad vigente **no se ve nunca** hasta publicar (el docente sí la ve, `alumnos_con_notas`).
3. **`estado` de la unidad:** `publicada`; `sin_publicar` si venció su `fin_unidad` sin publicar (queda en blanco y cuenta 0,
   regla 11); `pendiente` si no (aún no toca o está vigente). Una unidad sin evaluaciones es `pendiente` y no cuenta ni
   bloquea. `limite` es el `fin_unidad` y `publicada_el`, la fecha de Lima de la publicación.
4. **`promedio`** (entero, regla 10, el mismo cálculo del docente) solo si ninguna unidad con evaluaciones está `pendiente`; si
   no, `null`. Una unidad publicada con notas faltantes sale con `nota` `null` y cuenta 0.
5. Sin campo «aprobado»: 11 es la nota aprobatoria (`NOTA_MINIMA`) y el front la usa solo para el color.

**Registro de asistencia (RF-26, RF-27)**
1. **Sesión** = `(horario_id, semana)`: un bloque de la sección (teoría) o de uno de sus grupos (práctica o laboratorio),
   semanas 1 a 16; 16 × bloques son las «programadas» de la regla 8. `fecha` = `periodo.inicio + 7·(semana−1) + (dia−1)` y
   empieza en `fecha + hora_inicio` (Lima).
2. `GET /api/v1/secciones/{seccion_id}/sesiones` (solo docente, sección suya; si no existe o es ajena, `403`) devuelve las
   sesiones por semana, día y hora de inicio: `{horario_id, semana, tipo, grupo, fecha, inicio, fin, aula, estado, ahora}`.
3. **Estado:** `registrada` si tiene alguna marca; si no, `programada` si empieza después de `ahora()` y `pendiente` si
   ya empezó. `ahora` es verdadero entre el inicio y el fin de la clase (`ahora()` respeta `FECHA_DEMO`: la fecha es la
   de la demo y la hora, la real).
4. `GET …/sesiones/{horario_id}/{semana}` agrega `registrada_en` (la mayor de las marcas), `marcados` y los alumnos con su
   marca (`A`, `T`, `F`, `J` o `null`), `faltas`, `programadas` e `inhabilitado` **del curso** (salen de
   `asistencia_de_seccion`, sin repetir la regla 8). Alumnos: en teoría toda la matrícula `completado` de la sección; en
   práctica o laboratorio, solo los del grupo del bloque. Un horario que no es de la sección da `403` (no revela qué
   existe); semana fuera de 1 a 16 o id inválido, `422`.
5. `PUT` en la misma ruta recibe `{"marcas": [{"detalle_id", "estado"}]}` con **todos** los alumnos de la sesión, una
   marca cada uno, y guarda en una transacción (todo o nada) con un upsert que solo toca las filas cambiadas, así
   `registrada_en` cambia solo en las marcas nuevas o corregidas. `409` si el periodo de la sección no es el actual o la
   sesión todavía no empieza; `422` si la lista está vacía, repite, trae un alumno ajeno o deja a uno sin marcar, o un estado no
   es A, T, F ni J. Se puede corregir cualquier sesión ya empezada, sin ventana de tiempo. Dos guardados a la vez: gana el último.
6. No se audita (basta `registrada_en`), no se quitan marcas (solo se cambia de estado) y no hay tablas nuevas. Inhabilitar
   solo informa: la etiqueta es del front.
7. **Seed:** en las 3 secciones del docente de la demo (ISEE504 01S y 02S, ISEE302 03S) la última sesión que ya empezó (3 dic,
   9:40) queda sin marcas, para que la demo tenga una `pendiente`; el resto del seed no cambia.
8. **Asistencia del estudiante (8.2):** `GET /api/v1/estudiante/asistencia` (solo estudiante: sin token `401`, otro rol `403`; sin
   parámetros, el alumno sale del token y el periodo es el actual) devuelve `{periodo, semana_actual, secciones}`. `periodo` es
   `null` sin periodo en curso y `secciones` va vacío sin matrícula `completado` (un borrador no cuenta); ambos con `200`.
   Cada sección, por código de curso, trae `programadas`, `totales {A, T, F, J}` (sus marcas guardadas, no las programadas),
   `porcentaje` e `inhabilitado` (los de `asistencia_de_seccion`, sin repetir la regla 8) y sus `bloques`: los de la sección y
   **los de su grupo**, no los de otros, cada uno con las 16 `semanas {semana, fecha, marca, ahora}`. `marca` es `null` si la clase
   aún no tiene marca (futura o sin registrar) y `ahora` lo calcula el back. El alumno ve solo sus marcas; solo lee, sin auditoría.

**Constancia con PDF y QR (RF-19, RF-32)**
1. `GET /api/v1/matricula/{periodo}/constancia` (solo estudiante; `periodo` es el código, p. ej. `2027A`) entrega el PDF de
   su matrícula `completado` de **cualquier periodo** (pasado, en curso o futuro). Periodo inexistente, sin matrícula o en
   borrador responde `404` «No tienes una matrícula completada en ese periodo.». Es un `GET` idempotente aunque
   la primera vez crea el `Documento` (código de verificación único, y una entrada de auditoría `crear`); cada descarga
   reutiliza ese código. Responde `Content-Disposition: inline; filename="Constancia_Matricula_{periodo}_{número}.pdf"`.
2. `matricula.service.datos_constancia` reúne los cursos (código, nombre, créditos, sección y grupo, y su horario por día
   y hora, sin aula), el total de créditos, el código de estudiante, el plan y la sede; `constancias.service.constancia_pdf`
   le suma el titular y la fecha de emisión (hora de Lima), arma el HTML con la plantilla `constancia.html` y un QR que
   apunta a `/verificar/{código}`, y escribe el código también en texto por si el QR no se lee. Una hoja A4.
3. WeasyPrint genera el PDF fuera del bucle async y se entrega. Detalle técnico: [ARCHITECTURE.md](ARCHITECTURE.md).
4. **Reconocimiento de mérito (RF-25, RF-32):** `GET /api/v1/estudiante/merito/{periodo}/reconocimiento` (solo estudiante;
   `periodo` es el código) entrega un PDF A4 solo si `evaluacion.merito.merito_de` da `puesto ≤ 3` (con empate puede haber más
   de tres en el podio; el texto dice «(compartido)»). Periodo inexistente, en curso o fuera del podio responde un solo `404`
   «No figuras entre los tres primeros puestos de ese periodo.». Es de solo lectura: **sin QR, sin `documento`, sin auditoría
   y sin `commit`**; se genera al pedirlo y su N.º de registro se calcula: `OM-{periodo}-{puesto:03d}-{código_estudiante}`.
   La fecha de emisión es `hoy()`. Responde `Content-Disposition: inline; filename="Reconocimiento_{periodo}.pdf"`.

**Deudas y pagos (RF-35)**
1. `GET /api/v1/estudiante/deuda` (solo estudiante; `401` sin token, `403` si no lo es) da `deuda_pendiente`,
   `pendientes` (`id`, `concepto`, `periodo`, `emitida_el`, `vence_el`, `dias_para_vencer` según `hoy()`,
   `monto_centimos`, `codigo_pago`; por vencimiento) y `pagos` (`fecha`, `concepto`, `periodo`, `recibo`,
   `monto_centimos`; del más reciente al más antiguo). `periodo` es `null` si el concepto no es de un periodo. Solo lee.
2. Una deuda está pagada si tiene un `pago` `succeeded`; no se guarda ningún estado aparte, y con eso bloquea la
   matrícula y avisa en la portada.
3. `POST /api/v1/estudiante/deudas/{deuda_id}/pagar` (sin cuerpo: monto, moneda y concepto salen de la base) devuelve
   `{url}` de Stripe Checkout (solo tarjeta, en `pen`), creando su cliente de Stripe si falta. Reutiliza la página
   abierta; si venció (24 h) crea otra. `404` si no existe o no es suya; `409` «Esta deuda ya está pagada.» o «Tu pago
   se está confirmando.» (Stripe ya cobró y falta el aviso); `502` si Stripe falla; `503` sin claves de prueba. La
   página vuelve a `PAGOS_URL_RETORNO` con `?pago=ok` o `?pago=cancelado`, que no prueban nada.
4. `POST /api/v1/pagos/webhook` (sin sesión) verifica la firma `Stripe-Signature` sobre el cuerpo crudo (tolerancia de
   5 min; mala, `400`). Solo con `checkout.session.completed` pagado y una sesión guardada crea el `pago` (lo que cobró
   Stripe, recibo `R-0045-{200000+id}`) y su entrada de auditoría, una sola vez aunque el aviso se repita. Lo demás
   responde `200` sin cambios.
5. El seed emite a los 90 el derecho de matrícula 2027A (S/ 120.00, vence el 26-03-2027) y lo deja pagado salvo a 9
   (uno de cada diez, p. ej. María José Chávez, 2415210309) y a Alejandra Quispe (2415210318), que además tiene seis
   pagos anteriores.

**Verificación pública (`/verificar/{código}`)**
1. Quien escanea el QR abre la página pública del front, sin sesión.
2. El front consulta `GET /api/v1/verificar/{código}`: público (sin Clerk) y de solo lectura. Responde `200` con
   `{"titular": "Alejandra Quispe Huamán", "emitido_en": "2026-12-03T10:15:00-05:00"}` o `404` con
   `{"detail": "No existe un documento con ese código."}`, también si el código está mal escrito.
3. Se muestra si el documento existe, de quién es y cuándo se emitió, sin más datos personales.

## 8. Hoja de ruta

Sigue las listas del tablero SGA-PW.

| Fase | Contenido |
|---|---|
| 0. Base transversal | esqueleto y valores del reglamento hechos; modelos, migraciones y seed; auditoría |
| | Clerk en backend y front; armazón del front (BarraSGA, alertas fijas, menús por rol); componentes compartidos |
| | PDF con QR y verificación; utilidad de Excel; Cloudinary |
| 1. Acceso | inicio de sesión con Clerk; invitación y recuperación de acceso |
| 2. Estudiante · Inicio | espacio de trabajo del estudiante (anuncios y accesos fijos, clases de hoy, Mi matrícula) |
| 3. Estudiante · Matrícula y pagos | matrícula regular con validaciones, constancia con QR, verificación pública `/verificar/{código}`, deudas y pagos |
| 4. Estudiante · Mis clases | mis cursos, horario (con Excel), sílabo y material |
| 5. Docente · Inicio y carga académica | espacio de trabajo con calendario académico, secciones y alumnos, horario |
| 6. Docente · Evaluación y notas | fórmula editable, notas, publicación por unidad, bloqueo por fecha límite, cierre del acta al vencer la Unidad 4 y Excel de notas |
| 7. Docente · Clase | asistencia, material y sílabo |
| 8. Estudiante · Notas y asistencia | calificaciones y asistencia |
| 9. Estudiante · Avance académico | plan académico con equivalencias, orden de mérito y reconocimiento en PDF |
| 10. Pagos Stripe | pagos con Stripe en modo prueba (hecho, MODELO-DATOS §7); excepción autorizada de deuda (futuro) |
| Futuro | lo de «Fuera del MVP (futuro)»: panel de administración, roles de coordinación, secretaría y administración, trámites, reportes, rectificación y retiro, matrícula extemporánea, número de matrículas por curso, corrección de notas, habilitar una unidad vencida, cambio de rol, admisión, titulación, tutoría, prácticas, investigación, integraciones y app móvil |

## 9. Pendiente

**Decidido: mapa rol → permisos** (tarjeta 0.6). En el MVP, el permiso es el propio rol: cada endpoint declara
`requiere_rol("estudiante")` o `requiere_rol("docente")`. El estudiante ve sus pantallas y solo lo suyo; el docente, sus
pantallas y solo sus secciones (la pertenencia la valida cada servicio). El front recibe los roles en `GET /api/v1/yo`
y solo los usa para ocultar menús; el backend decide. Una tabla de permisos hará falta cuando un tercer rol comparta
parte de ellos (coordinación, futuro).

**Decidido, futuro:** el número de matrículas por curso (cuántas veces se puede llevar uno) queda fuera del MVP.

**Decidido: reglas de los datos ficticios** (tarjeta 0.5). Cada cohorte de ingreso abre en cada periodo las secciones de
los cursos de su ciclo, tantas como alumnos/22 hacia arriba; la teoría y la práctica se dictan en la sección y el
laboratorio, en un grupo `90G` de cupo 22. En 2027A, ISEE601 01S y ISEE603 01S suman grupos de laboratorio (91G y
92G), ISEE602 01S e ISEE605 01S dictan la práctica en sus grupos 90G y 91G, y se abre el electivo ISEE8E1; el cupo de
un grupo es 22 entre los grupos de su sección, hacia arriba (11 con 2, 8 con 3). Docente, aula y alumno nunca tienen
dos clases a la vez. La matrícula toma
los cursos del ciclo (o de uno anterior sin aprobar) con prerrequisitos aprobados, primero los que son requisito de
otro curso, hasta 22 créditos y en secciones con cupo y sin cruces; lo que no entra queda pendiente. En periodos pasados
todos aprueban (notas de 11 a 20).

**Decidido: volumen del seed.** 1 facultad, 1 escuela (Ingeniería de Sistemas) y 1 sede (Callao). Planes 2019, 2023 y
2026, de unos 66 cursos cada uno. Periodos de 2024B a 2027A. Unos 12 docentes y unos 90 estudiantes; cupo de 22 por sección.
Incluye a Alejandra Quispe Huamán (2415210318) y al Dr. Jorge Villanueva. Correos `@unac.edu.pe` ficticios.

**Decidido: seed de producción.** Además del demo, `app.seed.produccion` deja un estado limpio sin vaciar la base: 4 docentes, 7 cursos del ciclo 1 (plan 2026, cupo 22) con horario sin cruces y 70 estudiantes ficticios (10 distintos por curso, cada uno en una sola sección), sin notas, asistencia, actas ni deudas. Los estudiantes reales (hasta 12, correo `@unac.edu.pe`) se dan de alta con `app.seed.reales` y reciben la deuda del derecho de matrícula; las cuentas de los docentes y de los reales se crean en Clerk (RF-01, sin cambios). Se niega si la base ya tiene datos.

**Pendiente: desbloquear una matrícula completada.** Hoy no hay forma de hacerlo desde la app (regla de **Bloqueo** en
§7, «Matrícula (RF-16, RF-20)», punto 3). Lo hará personal administrativo, rol futuro, después del MVP. Mientras tanto, para
repetir una demo hay que correr el seed otra vez.

**Pendiente: tope de créditos en el `PUT`.** `PUT /api/v1/matricula` acepta una lista que pasa del máximo de créditos:
hoy solo la pantalla impide marcar un curso que pase de 22 y `completar` lo rechaza (regla 2). Que el `PUT` también
lo rechace cambia el contrato y va por spec.
