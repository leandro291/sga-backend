# SYSTEM-DESIGN · SGA

Qué hace el sistema: alcance, roles, requisitos, reglas, datos y flujos. Es el único documento de este tipo del
proyecto; el front lo enlaza. Cómo está hecho el backend: [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Visión y alcance

Intranet académica universitaria con un panel administrativo mínimo: estudiantes, docentes y personal gestionan el
ciclo académico (matrícula, horarios, notas, asistencia, avance curricular y trámites). Cubre varias facultades,
escuelas y sedes, con la UNAC como referencia y sus reglamentos. Es un proyecto académico: **datos ficticios**,
correos `@unac.edu.pe` inventados.

- **Incluido:** portal del estudiante, del docente, de coordinación y secretaría; panel administrativo (facultades,
  escuelas, planes, cursos, prerrequisitos, periodos, secciones, grupos, aulas, horarios, docentes, usuarios y
  roles); autenticación por rol y auditoría básica.
- **Simplificado:** pagos, anuncios, notificaciones, constancias y reportes (ver abajo).
- **Fuera (fases futuras):** admisión, pagos y tesorería reales, becas, grados y títulos, convalidaciones, tutoría,
  prácticas, investigación, evaluación docente, integraciones reales, analítica avanzada, app móvil y LMS propio.
  Los roles Postulante, Tesorería, Tutor y Egresado también quedan fuera.

**Estáticos por ahora** (decidido por el director; no son pendientes). `Deuda`, `Anuncio` y `Notificación` no tienen
módulo de backend, tabla ni endpoints propios; se reconsidera si dejan de serlo.
- **Anuncios y notificaciones:** textos fijos de ejemplo que pinta el front. No reaccionan a notas, vencimientos ni
  trámites reales; así se simplifican RF-43 y RF-44.
- **Deuda y pagos simulados:** la deuda es un dato fijo de cada estudiante (pagada o pendiente) que pone el seed. El
  servicio de matrícula lo lee para bloquear (RF-16, RF-35, regla 3) y el front lo muestra. Una deuda solo en el
  front no bloquearía nada y la validación va siempre en el backend; un dato del estudiante lo cumple sin módulo
  ni modelo propio. La excepción autorizada de la regla 3 se simula cambiando ese dato en el seed. No hay pasarela
  ni conciliación; Stripe en modo prueba (orden de pago y «Verificar pago») queda como nota, no descartado.

## 2. Roles

| Rol | Responsabilidades | Alcance |
|---|---|---|
| Estudiante | matricularse; consultar cursos, notas, asistencia y avance; solicitar trámites | incluido |
| Docente | sus secciones, notas, asistencia, sílabos y materiales | incluido |
| Coordinador / Director de escuela | planes, programación, aprobación de actas, reportes de su escuela | incluido |
| Secretaría académica | calendario, apertura y cierre de matrícula, trámites y constancias | incluido |
| Administrador | usuarios, roles, parámetros y auditoría | incluido |

Los roles viven en nuestra BD; un usuario puede tener varios (RF-03).

## 3. Requisitos funcionales

Alcance entre paréntesis: Incluido, Simplificado o Fuera. Los números no se reutilizan: los specs citan RF-xx.

**Usuarios y seguridad (incluido)**
- RF-01 Autenticación y recuperación de acceso con Clerk, por invitación y con correos `@unac.edu.pe`; el backend no guarda contraseñas.
- RF-02 Control de acceso por rol y por organización (facultad, escuela, sede).
- RF-03 Varios roles por usuario, con cambio entre ellos.
- RF-04 Auditoría de acciones sensibles (quién, cuándo, qué cambió).

**Estructura académica (incluido)**
- RF-05 Alta y edición de facultades, escuelas, carreras y sedes.
- RF-06 Planes de estudio versionados, con vigencia y varios planes activos a la vez.
- RF-07 Cursos: ciclo, créditos, condición (obligatorio o electivo), tipo de hora, horas de teoría, práctica y laboratorio.
- RF-08 Prerrequisitos y correquisitos.
- RF-09 Créditos electivos requeridos por plan.
- RF-10 Calendario académico por periodo (matrícula, clases, evaluaciones, cierre de actas).

**Programación académica (incluido)**
- RF-11 Secciones y grupos (teoría, práctica, laboratorio) con cupo máximo.
- RF-12 Docentes, aulas y horarios, sin cruces de docente, aula ni grupo.
- RF-13 Reporte de horarios filtrable por organización, periodo y sede, exportable a PDF y XLS.

**Matrícula (incluido)**
- RF-16 Matrícula en línea con validación de prerrequisitos y correquisitos, cruce de horarios, cupos por sección y grupo, máximo de créditos y deuda pendiente.
- RF-17 Tipos de matrícula: regular y extemporánea.
- RF-18 Rectificación y retiro de cursos, con estado y trazabilidad (la reserva de matrícula queda fuera).
- RF-19 Constancia de matrícula imprimible, con código QR de verificación.
- RF-20 La matrícula es un documento con estados: borrador, completado, rectificado, anulado.

**Evaluación (incluido)**
- RF-21 Estructura de evaluación por sección (unidades, pesos, criterios).
- RF-22 Registro de notas por el docente y promedios automáticos.
- RF-23 Cierre de actas y rectificación de notas con autorización y auditoría.
- RF-24 Consulta de notas del estudiante, con promedio ponderado y acumulado.
- RF-25 Orden de mérito.

**Asistencia y expediente (incluido, sin convalidaciones)**
- RF-26 Asistencia por sesión.
- RF-27 Alertas por inasistencias e inhabilitación según reglamento.
- RF-28 Historial académico completo.
- RF-29 Avance curricular: aprobados, pendientes, créditos acumulados y electivos.

**Trámites, documentos y pagos (simplificado)**
- RF-31 Solicitudes en línea (constancias, certificados, retiros) con seguimiento por estados.
- RF-32 Constancias y certificados en PDF con QR verificable.
- RF-35 Indicador de deuda del estudiante y bloqueo de matrícula por deuda: dato fijo del estudiante (sección 1).

**Docentes (incluido, sin evaluación docente)**
- RF-37 Carga académica, horario y sílabos por curso.
- RF-38 Materiales y enlace de clase virtual.

**Comunicación y reportes (simplificado)**
- RF-43 Anuncios académicos y banners: textos fijos de ejemplo.
- RF-44 Alertas y notificaciones dentro de la intranet: textos fijos de ejemplo.
- RF-45 Accesos directos a servicios externos (aula virtual, encuestas, asistente virtual).
- RF-46 Reportes básicos de matrícula, rendimiento y carga docente.
- RF-47 Exportación a PDF y XLS.

**Fuera de alcance:** RF-14 postulantes y admisión; RF-15 expediente automático del ingresante (los estudiantes ya
existen como datos ficticios); RF-30 convalidaciones; RF-33 grados y títulos; RF-34 conceptos de pago, becas y
descuentos; RF-36 conciliación con bancos; RF-39 evaluación docente; RF-40 tutoría; RF-41 prácticas
preprofesionales; RF-42 investigación y repositorio; RF-48 reportes para entes reguladores.

## 4. Reglas de negocio

Los valores concretos están por confirmar con el reglamento de la UNAC.

1. Sin prerrequisitos aprobados no hay matrícula en el curso.
2. El total de créditos matriculados no supera el máximo del periodo.
3. No hay matrícula con deuda pendiente, salvo excepción autorizada (se simula cambiando el dato en el seed).
4. Una sección no supera su cupo; los grupos tienen cupo propio.
5. Sin cruces de horario del estudiante, del docente ni del aula.
6. Las notas no se modifican tras el cierre de acta sin autorización y auditoría.
7. El estudiante se rige por el plan de su ingreso, salvo cambio autorizado.
8. La inhabilitación por inasistencia sigue el porcentaje del reglamento.

## 5. Entidades

Columnas, tipos y relaciones: [MODELO-DATOS.md](MODELO-DATOS.md), la única fuente del modelo de datos.

`Organización` · `Sede` · `Carrera` · `PlanDeEstudios` · `Curso` · `Prerrequisito` · `Equivalencia` · `Periodo` ·
`EventoCalendario` · `Sección` · `Grupo` · `Horario` · `Aula` · `TemaSemana` · `Material` · `Persona` · `Docente` ·
`Estudiante` · `Matrícula` · `DetalleMatrícula` · `DetalleMatrículaGrupo` · `Unidad` · `Evaluación` · `Calificación` ·
`Asistencia` · `Acta` · `TipoTrámite` · `Trámite` · `Documento` · `Usuario` · `Rol` · `UsuarioRol` · `Auditoría`.

La fase futura de pagos (`ConceptoPago`, `Deuda` y `Pago`) está dibujada en [MODELO-DATOS.md](MODELO-DATOS.md), sin construir.

`Deuda`, `Anuncio` y `Notificación` son estáticos (sección 1): la deuda es un campo del `Estudiante` que pone el
seed; anuncios y notificaciones no se guardan. Módulos: [ARCHITECTURE.md](ARCHITECTURE.md).

## 6. No funcionales y escala

| Categoría | Requisito |
|---|---|
| Rendimiento y disponibilidad | unos 100 usuarios concurrentes, con picos en la matrícula y el cierre de actas; pruebas de carga básicas; la arquitectura no debe impedir escalar |
| Seguridad y privacidad | acceso por rol, validación de entradas en el backend, auditoría; sin contraseñas propias (Clerk); solo datos ficticios, con diseño apto para la normativa de datos personales |
| Usabilidad y localización | responsive y accesible (WCAG), primero para celular; interfaz en español, fechas y formatos locales |
| Escalabilidad y mantenibilidad | varias facultades, escuelas y sedes; reglas de negocio centralizadas en los servicios y configurables |
| Interoperabilidad y trazabilidad | API documentada (OpenAPI); auditoría de notas, matrícula y cambios de configuración |

## 7. Flujos

**Inicio de sesión (Clerk)**
1. La persona existe en la BD (por el seed o el panel) y el backend crea su usuario en Clerk con su `external_id`.
2. Ingresa por invitación en el front, con los flujos de Clerk (incluida la recuperación de acceso, RF-01).
3. El front envía el token de sesión en `Authorization: Bearer`; el backend lo verifica (si falta `external_id`, `403`).
4. Con `external_id` busca a la persona y sus roles en la BD, y decide qué puede hacer.

**Matrícula (RF-16, RF-20)**
1. El estudiante arma su matrícula (borrador) eligiendo secciones y grupos; es regular o extemporánea (RF-17).
2. Al confirmar, el servicio valida: prerrequisitos y correquisitos (regla 1), máximo de créditos (2), deuda
   pendiente (3, el dato fijo del estudiante), cupos de sección y grupo (4), cruces de horario (5) y plan de ingreso (7).
3. Si algo falla, se rechaza con el motivo. Si todo pasa, la matrícula queda `completado`.
4. Rectificar o retirar cursos la pasa a `rectificado` con trazabilidad (RF-18); `anulado` la deja sin efecto.

**Constancia con PDF y QR (RF-19, RF-32)**
1. El estudiante la pide (matrícula o trámite) y el servicio crea el `Documento` con un código de verificación único.
2. Se arma el HTML con una plantilla y los datos, más un QR que apunta a `/verificar/{código}`.
3. WeasyPrint genera el PDF fuera del bucle async y se entrega. Detalle técnico: [ARCHITECTURE.md](ARCHITECTURE.md).

**Verificación pública (`/verificar/{código}`)**
1. Quien escanea el QR abre la página pública del front, sin sesión.
2. El front consulta al backend con el código (endpoint público de solo lectura, por definir en su contrato).
3. Se muestra si el documento existe, de quién es y cuándo se emitió, sin más datos personales.

## 8. Hoja de ruta

| Fase | Contenido |
|---|---|
| 0. Esqueleto (hecha) | API con `/salud`, BD, migraciones, CI y límites entre capas; front con su base |
| 1. Base y datos mock | usuarios y roles, estructura académica, datos de ejemplo y panel administrativo mínimo |
| 2. Portal del estudiante | inicio, matrícula con validaciones, mis cursos, horario, avance curricular y constancia |
| 3. Portal del docente | mis secciones, notas y asistencia, cierre de actas, sílabos y materiales |
| 4. Trámites y cierre | trámites, notificaciones, anuncios (textos fijos), reportes básicos y auditoría |
| Futuro | admisión, pagos, titulación, tutoría, prácticas, investigación, integraciones y app móvil |

## 9. Pendiente

- Valores del reglamento (máximo de créditos, % de inhabilitación, escala de notas, matrículas por curso) y datos
  ficticios (volumen y reglas: escuelas, planes, docentes, estudiantes, prerrequisitos, cruces, cupos).
- Mapa rol → permisos y cómo llega al front (el front solo oculta; el backend decide).
- Transiciones exactas de los estados de la matrícula y contrato del endpoint público de verificación.
