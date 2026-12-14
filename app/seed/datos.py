"""Datos fijos del lienzo «SGA · Rediseño visual» y listas para generar el resto.

Solo constantes, sin lógica. Cada bloque nombra la pantalla del lienzo de la que sale.
Días: 0 = lunes. Franjas: índice en `FRANJAS`; un `largo` de 2 ocupa dos seguidas.
"""

from datetime import date, time
from typing import NamedTuple

from app.modules.pagos.service import DERECHO_DE_MATRICULA

SEMILLA = 2026
# `app.seed.avanzados`: nota media de cada alumno (por orden del CSV) y los cursos de
# los ciclos 1 a 4 que no cursa (ninguno es requisito de otro).
NIVELES = (17, 15, 13, 12)
SIN_CURSAR = ("ISEE304", "ISEE406")
MESES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
CUPO = 22
MAX_CREDITOS = 22
SEDE = "Callao"
GRUPO_LABORATORIO = "90G"
PERIODO_ACTUAL = "2026B"
DIAS_PERIODO = 110  # del lunes de la semana 1 al sábado de la 16
# Instante de referencia: hoy a esta hora, en Lima (decisión 5).
HORA_REFERENCIA = time(9, 40)

# Calendario académico (decisión 7): código y lunes de la semana 1.
PERIODOS = (
    ("2024B", date(2024, 9, 2)),
    ("2025A", date(2025, 4, 7)),
    ("2025B", date(2025, 9, 1)),
    ("2026A", date(2026, 4, 6)),
    ("2026B", date(2026, 8, 31)),
    ("2027A", date(2027, 3, 29)),
)

# Las 8 franjas de 100 min de Horario y Matrícula, con el receso del mediodía.
FRANJAS = (
    (time(8, 0), time(9, 40)),
    (time(9, 40), time(11, 20)),
    (time(11, 20), time(13, 0)),
    (time(13, 50), time(15, 30)),
    (time(15, 30), time(17, 10)),
    (time(17, 10), time(18, 50)),
    (time(18, 50), time(20, 30)),
    (time(20, 30), time(22, 10)),
)

# Estructura (decisión 6; la UNAC y la facultad son datos de referencia).
UNIVERSIDAD = "Universidad Nacional del Callao"
FACULTAD = "Facultad de Ingeniería Industrial y de Sistemas"
ESCUELA = "Escuela Profesional de Ingeniería de Sistemas"
DEPARTAMENTO = "Departamento Académico de Ingeniería de Sistemas"
CARRERA = "Ingeniería de Sistemas"
AULAS = tuple(f"Aula {piso}{n:02d}" for piso in (1, 2, 3) for n in range(1, 11))
LABORATORIOS = (
    "Lab. de Cómputo 1",
    "Lab. de Cómputo 2",
    "Lab. de Cómputo 3",
    "Lab. de Cómputo 4",
    "Lab. de Física 1",
    "Lab. de Electrónica 1",
)

# Plan Académico: planes de estudio (año, nombre, resolución, vigente desde, estado).
PLANES = (
    (2019, "Plan de estudios 2019", "Res. N.º 087-2019-CU", "2019A", "cerrado"),
    (2023, "Plan de estudios 2023", "Res. N.º 012-2023-CU", "2023A", "vigente"),
    (2026, "Plan de estudios 2026", "Res. N.º 041-2026-CU", "2026A", "vigente"),
)
CREDITOS_ELECTIVOS = 9  # dato ficticio
PREFIJO_2019 = "SIS"  # el 2019 cambia «ISE» por este prefijo

# Plan Académico: los 66 cursos del plan 2023
# (código, nombre, créditos, tipo de hora, prerrequisitos, electivo).
CURSOS_2023 = (
    ("ISEG101", "Matemática Básica", 4, "TP", (), False),
    ("ISEG102", "Comunicación Oral y Escrita", 3, "TP", (), False),
    ("ISEG103", "Introducción a la Ingeniería de Sistemas", 3, "TP", (), False),
    ("ISEG104", "Química General", 3, "TL", (), False),
    ("ISEG105", "Metodología del Trabajo Universitario", 2, "TP", (), False),
    ("ISEG106", "Desarrollo Personal y Liderazgo", 2, "P", (), False),
    ("ISEG107", "Fundamentos de Programación", 4, "TL", (), False),
    ("ISEG201", "Cálculo Diferencial", 4, "TP", ("ISEG101",), False),
    ("ISEG202", "Física I", 4, "TL", ("ISEG101",), False),
    ("ISEG203", "Álgebra Lineal", 3, "TP", ("ISEG101",), False),
    ("ISEG204", "Programación Orientada a Objetos", 4, "TL", ("ISEG107",), False),
    ("ISEG205", "Realidad Nacional", 2, "TP", (), False),
    ("ISEG206", "Dibujo de Ingeniería", 3, "TL", (), False),
    ("ISEG207", "Ecología y Desarrollo Sostenible", 2, "TP", (), False),
    ("ISEE301", "Cálculo Integral", 4, "TP", ("ISEG201",), False),
    ("ISEE302", "Física II", 4, "TL", ("ISEG202",), False),
    ("ISEE303", "Estructura de Datos", 4, "TL", ("ISEG204",), False),
    ("ISEE304", "Matemática Discreta", 3, "TP", ("ISEG203",), False),
    ("ISEE305", "Base de Datos I", 4, "TL", ("ISEG204",), False),
    ("ISEE306", "Teoría General de Sistemas", 3, "TP", ("ISEG103",), False),
    ("ISEE307", "Estadística y Probabilidades", 3, "TP", ("ISEG201",), False),
    ("ISEE401", "Ecuaciones Diferenciales", 4, "TP", ("ISEE301",), False),
    ("ISEE402", "Base de Datos II", 4, "TL", ("ISEE305",), False),
    ("ISEE403", "Programación Web I", 4, "TL", ("ISEE303",), False),
    ("ISEE404", "Electrónica y Circuitos", 3, "TL", ("ISEE302",), False),
    ("ISEE405", "Contabilidad y Finanzas", 3, "TP", (), False),
    ("ISEE406", "Análisis y Diseño de Sistemas", 4, "TP", ("ISEE306",), False),
    ("ISEE407", "Estadística Inferencial", 3, "TP", ("ISEE307",), False),
    ("ISEE501", "Costos y Presupuesto", 4, "TP", ("ISEE405",), False),
    ("ISEE502", "Investigación de Operaciones", 4, "TP", ("ISEE401", "ISEE407"), False),
    ("ISEE503", "Programación Web II", 4, "TL", ("ISEE403",), False),
    ("ISEE504", "Sistemas Digitales", 4, "TP", ("ISEE404",), False),
    ("ISEE505", "Base de Datos III", 4, "TL", ("ISEE402",), False),
    ("ISEE601", "Ingeniería de Software I", 4, "TL", ("ISEE503",), False),
    ("ISEE602", "Redes y Comunicaciones I", 4, "TP", ("ISEE504",), False),
    ("ISEE603", "Sistemas Operativos", 4, "TL", ("ISEE504",), False),
    ("ISEE604", "Inteligencia de Negocios", 4, "TL", ("ISEE505",), False),
    ("ISEE605", "Gestión de Proyectos de TI", 3, "TP", ("ISEE501",), False),
    ("ISEE6E1", "Desarrollo de Videojuegos", 3, "TP", (), True),
    ("ISEE701", "Inteligencia Artificial", 4, "TL", ("ISEE601",), False),
    ("ISEE702", "Ingeniería de Software II", 4, "TL", ("ISEE601",), False),
    ("ISEE703", "Redes y Comunicaciones II", 4, "TL", ("ISEE602",), False),
    ("ISEE704", "Seguridad de la Información", 3, "TP", ("ISEE603",), False),
    ("ISEE705", "Arquitectura Empresarial", 3, "TP", ("ISEE604",), False),
    ("ISEE706", "Simulación de Sistemas", 4, "TL", ("ISEE502",), False),
    ("ISEE801", "Auditoría de Sistemas", 3, "TP", ("ISEE704",), False),
    ("ISEE802", "Computación en la Nube", 4, "TL", ("ISEE703",), False),
    ("ISEE803", "Minería de Datos", 4, "TL", ("ISEE701",), False),
    ("ISEE804", "Calidad de Software", 3, "TP", ("ISEE702",), False),
    ("ISEE805", "Gestión de Servicios de TI", 3, "TP", ("ISEE705",), False),
    ("ISEE806", "Seminario de Tesis I", 3, "TP", ("ISEE702",), False),
    ("ISEE8E1", "Desarrollo de Aplicaciones Móviles", 3, "TL", ("ISEE503",), True),
    ("ISEE8E2", "Internet de las Cosas", 3, "TL", ("ISEE504",), True),
    ("ISEE901", "Seminario de Tesis II", 3, "TP", ("ISEE806",), False),
    ("ISEE902", "Planeamiento Estratégico de TI", 3, "TP", ("ISEE805",), False),
    ("ISEE903", "Sistemas Distribuidos", 4, "TL", ("ISEE802",), False),
    ("ISEE904", "Emprendimiento Tecnológico", 3, "TP", (), False),
    ("ISEE905", "Ingeniería Económica", 3, "TP", ("ISEE501",), False),
    ("ISEE906", "Gobierno de TI", 3, "TP", ("ISEE801",), False),
    ("ISEE9E1", "Ciencia de Datos", 3, "TL", ("ISEE803",), True),
    ("ISEE9E2", "Robótica", 3, "TL", ("ISEE701",), True),
    ("ISEE1001", "Prácticas Preprofesionales", 2, "P", ("ISEE804",), False),
    ("ISEE1002", "Taller de Tesis", 4, "TP", ("ISEE901",), False),
    ("ISEE1003", "Deontología y Legislación Informática", 2, "TP", (), False),
    ("ISEE1004", "Gestión del Cambio Organizacional", 3, "TP", ("ISEE902",), False),
    ("ISEE1005", "Proyecto Integrador de Sistemas", 4, "TL", ("ISEE903",), False),
)
# Horas por semana (teoría, práctica, laboratorio) según tipo de hora y créditos.
HORAS = {
    "TP4": (3, 2, 0),
    "TP3": (2, 2, 0),
    "TP2": (1, 2, 0),
    "TL4": (3, 0, 2),
    "TL3": (2, 0, 2),
    "P2": (0, 4, 0),
}

# Plan Académico, pestaña de equivalencias: curso 2023 → (código, nombre, créditos,
# tipo) del plan 2026. ISEG206 no tiene equivalente; el resto es `directa`.
EQUIVALENCIAS_2026 = {
    "ISEG101": ("MB-101", "Matemática Básica", 4, "directa"),
    "ISEG107": ("PR-101", "Programación I", 4, "directa"),
    "ISEG204": ("PR-201", "Programación II", 4, "directa"),
    "ISEE303": ("PR-301", "Algoritmos y Estructuras de Datos", 5, "contenido"),
    "ISEE305": ("BD-301", "Bases de Datos", 4, "directa"),
    "ISEE402": ("BD-401", "Bases de Datos Avanzadas", 4, "directa"),
    "ISEE404": ("EL-301", "Electrónica Digital", 4, "contenido"),
    "ISEE504": ("EL-301", "Electrónica Digital", 4, "contenido"),
    "ISEE601": ("IS-501", "Ingeniería de Software", 5, "directa"),
}
SIN_EQUIVALENTE_2026 = "ISEG206"

# Nombres y apellidos del lienzo (Notas docente), ampliados.
NOMBRES = (
    "Adriana",
    "Bruno",
    "Carla",
    "Diego",
    "Elena",
    "Fabio",
    "Gabriela",
    "Hugo",
    "Irene",
    "Jhonatan",
    "Karen",
    "Luis",
    "Mariela",
    "Nicolás",
    "Olenka",
    "Piero",
    "Rocío",
    "Santiago",
    "Tatiana",
    "Ulises",
    "Vanessa",
    "Walter",
    "Yesenia",
    "Zaida",
    "Alexandra",
    "Brenda",
    "César",
    "Daniela",
    "Eduardo",
    "Fiorella",
    "Gonzalo",
    "Helena",
    "Iván",
    "Julia",
    "Kevin",
    "Lucía",
    "Mateo",
    "Natalia",
    "Óscar",
    "Pamela",
)
APELLIDOS = (
    "Aguilar",
    "Benites",
    "Cárdenas",
    "Ccama",
    "Delgado",
    "Escobar",
    "Figueroa",
    "Gamarra",
    "Herrera",
    "Huanca",
    "Inca",
    "Jiménez",
    "Llerena",
    "Lozano",
    "Mamani",
    "Navarro",
    "Ortiz",
    "Paredes",
    "Quispe",
    "Rivera",
    "Sánchez",
    "Torres",
    "Ugarte",
    "Valdivia",
    "Yauri",
    "Zapata",
    "Apaza",
    "Calderón",
    "Chávez",
    "Flores",
    "Gutiérrez",
    "Huamán",
    "Mendoza",
    "Poma",
    "Ramos",
    "Salazar",
    "Vargas",
    "Villena",
    "Condori",
    "Ccori",
)
GRADOS = ("Dr.", "Mg.", "Ing.", "Lic.")

# Docentes del lienzo (grado, nombres, apellido paterno, apellido materno).
# Los segundos apellidos que el lienzo no muestra son ficticios.
DOCENTES = (
    ("Dr.", "Jorge", "Villanueva", "Ríos"),
    ("Ing.", "Carmen", "Rojas", "Salazar"),
    ("Mg.", "Luis", "Paredes", "Cano"),
    ("Ing.", "Rosa", "Huamaní", "Quispe"),
    ("Mg.", "Pedro", "Cárdenas", "León"),
    ("Mg.", "Elena", "Ríos", "Mendoza"),
    ("Lic.", "Ana", "Torres", "Aguirre"),
    ("Ing.", "Miguel", "Soto", "Vilca"),
    ("Dr.", "Raúl", "Medina", "Castro"),
)
DOCENTES_GENERADOS = 3
VILLANUEVA = "Dr. Jorge Villanueva"

# Cohortes de ingreso (decisión 10): periodo, estudiantes, año del plan, prefijo
# del código y primer número libre del código `AA15210NNN`.
COHORTES = (
    ("2024B", 44, 2023, "24", 301),
    ("2025A", 12, 2023, "25", 101),
    ("2025B", 14, 2023, "25", 201),
    ("2026A", 10, 2026, "26", 101),
    ("2026B", 10, 2026, "26", 201),
)
# Deben el derecho 2027A uno de cada diez estudiantes (9 de 90) y Alejandra.
DEUDA_CADA = 10

# Notas docente: los 22 alumnos de ISEE504 02S (código, apellido paterno, materno,
# nombres, notas de U1 a U3, nota de U4 o None si falta). Todos ingresaron en 2024B.
ALUMNOS_ISEE504_02S = (
    ("2415210302", "Alvarado", "Ccori", "Diego Armando", (12, 14, 13), 15),
    ("2415210305", "Bendezú", "Ramos", "Lucía Fernanda", (16, 15, 17), 18),
    ("2315210411", "Castillo", "Huerta", "Kevin Jesús", (9, 10, 8), None),
    ("2415210309", "Chávez", "Llanos", "María José", (14, 13, 15), 14),
    ("2415210311", "Condori", "Apaza", "Brayan Alexis", (11, 12, 10), 12),
    ("2415210314", "Espinoza", "Vega", "Valeria Sofía", (18, 17, 19), 19),
    ("2415210315", "Flores", "Mamani", "Jhon Edson", (10, 9, 11), None),
    ("2415210320", "Gutiérrez", "Salas", "Camila Andrea", (15, 16, 14), 16),
    ("2415210322", "Huamán", "Torres", "Renzo Gabriel", (13, 11, 12), 7),
    ("2415210324", "Huaringa", "Poma", "Milagros Isabel", (17, 15, 16), 17),
    ("2315210428", "Lázaro", "Quiroz", "Sebastián", (8, 11, 9), None),
    ("2415210327", "Mendoza", "Ccahuana", "Angie Paola", (14, 16, 15), 15),
    ("2415210330", "Nolasco", "Rivas", "Jorge Luis", (12, 10, 13), 11),
    ("2415210333", "Palomino", "Yupanqui", "Nicole", (16, 18, 17), None),
    ("2415210335", "Pérez", "Arana", "Anthony Josué", (11, 13, 12), 13),
    ("2415210318", "Quispe", "Huamán", "Alejandra", (13, 8, 12), None),
    ("2415210338", "Ramírez", "Ochoa", "Daniela", (15, 14, 16), None),
    ("2415210341", "Rojas", "Inga", "Fabricio", (10, 12, 11), 9),
    ("2415210344", "Salazar", "Cueva", "Ximena", (17, 16, 18), 18),
    ("2315210447", "Tello", "Barrientos", "Gianfranco", (9, 11, 10), None),
    ("2415210350", "Vargas", "Chuquimango", "Rosa Elena", (14, 15, 13), 14),
    ("2415210353", "Zevallos", "Ponce", "Luis Miguel", (12, 13, 14), None),
)
ALEJANDRA = "2415210318"

# Deudas y pagos (lienzo, «Deudas y pagos»): montos en céntimos.
MONEDA = "pen"
MATRICULA = DERECHO_DE_MATRICULA
CONSTANCIA_NOTAS = "Constancia de notas"
CARNE = "Carné universitario"
CONCEPTOS = ((MATRICULA, 12000), (CONSTANCIA_NOTAS, 1000), (CARNE, 1500))
EMISION_2027A, VENCE_2027A = date(2026, 12, 2), date(2027, 3, 26)
PAGO_2027A = date(2026, 12, 3)
# Pagos anteriores de Alejandra: fecha, concepto, periodo y recibo. El carné es del
# año, no de un periodo.
PAGOS_ALEJANDRA = (
    (date(2026, 9, 14), CONSTANCIA_NOTAS, "2026A", "R-0045-118930"),
    (date(2026, 8, 12), MATRICULA, "2026B", "R-0045-118204"),
    (date(2026, 3, 20), CARNE, None, "R-0045-104477"),
    (date(2026, 3, 18), MATRICULA, "2026A", "R-0045-104120"),
    (date(2025, 8, 14), MATRICULA, "2025B", "R-0045-091532"),
    (date(2025, 3, 17), MATRICULA, "2025A", "R-0045-083318"),
)

# Plan Académico: nota final de Alejandra en los ciclos 1 a 4. Sin ISEE304 ni ISEE406
# (decisión 17: la regla 2 limita a 22 créditos y no son requisito de ningún curso).
NOTAS_FINALES_ALEJANDRA = {
    "ISEG101": 15,
    "ISEG102": 13,
    "ISEG103": 14,
    "ISEG104": 12,
    "ISEG105": 16,
    "ISEG106": 17,
    "ISEG107": 15,
    "ISEG201": 14,
    "ISEG202": 12,
    "ISEG203": 13,
    "ISEG204": 15,
    "ISEG205": 16,
    "ISEG206": 14,
    "ISEG207": 18,
    "ISEE301": 13,
    "ISEE302": 15,
    "ISEE303": 14,
    "ISEE305": 16,
    "ISEE306": 13,
    "ISEE307": 15,
    "ISEE401": 14,
    "ISEE402": 16,
    "ISEE403": 13,
    "ISEE404": 15,
    "ISEE405": 17,
    "ISEE407": 12,
}

# Orden de Mérito: el puesto de Alejandra entre los 44 de su cohorte (como el lienzo).
PUESTOS_ALEJANDRA = {"2024B": 15, "2025A": 3, "2025B": 19, "2026A": 2}

# Mis cursos, 2026A: curso → (sección, docente) de Alejandra. El horario se genera.
SECCIONES_2026A = {
    "ISEE401": ("01S", "Dr. Raúl Medina"),
    "ISEE402": ("01S", "Mg. Pedro Cárdenas"),
    "ISEE403": ("02S", "Ing. Rosa Huamaní"),
    "ISEE404": ("01S", "Ing. Miguel Soto"),
    "ISEE405": ("01S", "Lic. Ana Torres"),
    "ISEE406": ("01S", "Mg. Elena Ríos"),
    "ISEE407": ("01S", "Mg. Luis Paredes"),
}


class Pieza(NamedTuple):
    tipo: str  # T, P o L
    dia: int
    franja: int
    largo: int
    aula: str
    grupo: str | None = None  # None = se dicta en la sección
    asistencia: str = ""  # cadena de Alejandra por semana (Asistencia)


class SeccionFija(NamedTuple):
    curso: str
    codigo: str
    docente: str
    piezas: tuple[Pieza, ...]
    notas_alejandra: tuple[int, int, int] | None = None  # U1 a U3 (Calificaciones)
    enlace_clase: str | None = None


# Horario, Calificaciones, Asistencia y Horario docente: secciones de 2026B.
SECCIONES_2026B = (
    SeccionFija(
        "ISEE501",
        "01S",
        "Ing. Carmen Rojas",
        (
            Pieza("T", 0, 0, 2, "Aula 204", None, "AAAAAATAAAAAAA"),
            Pieza("P", 1, 2, 1, "Aula 204", None, "AAAAAAAAAAFAAA"),
        ),
        (14, 12, 15),
    ),
    SeccionFija(
        "ISEE502",
        "01S",
        "Mg. Luis Paredes",
        (
            Pieza("T", 1, 0, 2, "Aula 205", None, "AAATAAAAFAAAAA"),
            Pieza("P", 2, 3, 1, "Aula 108", "02P", "AAAAAJAAAAAAFA"),
        ),
        (9, 11, 10),
    ),
    SeccionFija(
        "ISEE503",
        "01S",
        "Ing. Rosa Huamaní",
        (
            Pieza("T", 0, 3, 1, "Aula 301", None, "AAAAAAAAAAAAAA"),
            Pieza(
                "L", 2, 0, 2, "Lab. de Cómputo 2", GRUPO_LABORATORIO, "AAAAAAAATAAAAA"
            ),
        ),
        (16, 18, 17),
        "https://example.com/aula-virtual/isee503-01s",
    ),
    SeccionFija(
        "ISEE504",
        "02S",
        VILLANUEVA,
        (
            Pieza("T", 3, 0, 1, "Aula 302", None, "AAAAFAAAAAAAAA"),
            Pieza("P", 3, 1, 2, "Aula 302", None, "AAAAFAAAAAAAA*"),
        ),
        (13, 8, 12),
    ),
    SeccionFija(
        "ISEE505",
        "01S",
        "Mg. Pedro Cárdenas",
        (
            Pieza("T", 3, 3, 1, "Aula 205", None, "AAAAAAAAAAAAA"),
            Pieza(
                "L", 3, 4, 2, "Lab. de Cómputo 3", GRUPO_LABORATORIO, "AAATAAAAAAAAA"
            ),
        ),
        (17, 9, 19),
    ),
    SeccionFija(
        "ISEE504",
        "01S",
        VILLANUEVA,
        (
            Pieza("T", 1, 3, 1, "Aula 302"),
            Pieza("P", 2, 0, 2, "Aula 302"),
        ),
    ),
    SeccionFija(
        "ISEE302",
        "03S",
        VILLANUEVA,
        (
            Pieza("T", 4, 0, 2, "Aula 108"),
            Pieza("L", 4, 2, 1, "Lab. de Física 1", GRUPO_LABORATORIO),
        ),
    ),
)

# Matrícula: secciones de 2027A (curso, sección, bloques: tipo, día, franja, largo y,
# opcional, el código del grupo; sin él, L va al 90G y P, a la sección). El cupo de un
# grupo es CUPO entre los grupos de su sección, hacia arriba.
# ISEE701 no tiene secciones (prerrequisito pendiente). El cupo manda: 22.
SECCIONES_2027A = (
    ("ISEE601", "01S", (("T", 0, 0, 1), ("L", 2, 3, 2), ("L", 3, 3, 2, "91G"))),
    ("ISEE601", "02S", (("T", 1, 3, 1), ("L", 4, 0, 2))),
    ("ISEE602", "01S", (("T", 3, 0, 1), ("P", 3, 1, 1, "90G"), ("P", 3, 2, 1, "91G"))),
    ("ISEE602", "02S", (("T", 2, 0, 1), ("P", 2, 1, 1))),
    (
        "ISEE603",
        "01S",
        (
            ("T", 3, 0, 1),
            ("L", 4, 3, 2),
            ("L", 1, 1, 2, "91G"),
            ("L", 3, 5, 2, "92G"),
        ),
    ),
    ("ISEE603", "02S", (("T", 1, 0, 1), ("P", 1, 1, 1))),
    ("ISEE604", "01S", (("T", 1, 4, 1), ("L", 0, 3, 2))),
    ("ISEE605", "01S", (("T", 4, 1, 1), ("P", 4, 2, 1, "90G"), ("P", 4, 3, 1, "91G"))),
    ("ISEE6E1", "01S", (("T", 5, 0, 2),)),
    ("ISEE8E1", "01S", (("T", 3, 1, 1), ("L", 3, 2, 1))),
)

# Constancia de matrícula: borrador 2027A de Alejandra (N.º 52-1068204, ciclo 06):
# curso, sección y grupo (None si la sección no tiene grupos).
MATRICULA_2027A_ALEJANDRA = (
    ("ISEE601", "01S", "90G"),
    ("ISEE602", "02S", None),
    ("ISEE603", "01S", "90G"),
    ("ISEE604", "01S", "90G"),
)
NUMEROS_ALEJANDRA = {"2026B": "52-1041877", "2027A": "52-1068204"}
COMPLETADA_ALEJANDRA_2026B = (date(2026, 8, 25), time(10, 30))

# Orden de las secciones de un curso por bloque de alumnos (el primero es el de
# Alejandra). Lo normal es 01S, 02S...; en el lienzo, 403 y 504 son 02S en su bloque
# y ISEE302 tiene una sola sección, la 03S.
ORDEN_SECCIONES = {
    ("2026A", "ISEE403"): ("02S", "01S"),
    ("2026B", "ISEE504"): ("02S", "01S"),
    ("2026B", "ISEE302"): ("03S",),
}

# Calificaciones, nombres de unidad de ISEE504 y fórmulas (decisión 13).
UNIDADES_ISEE504 = (
    "Lógica combinacional básica",
    "Circuitos combinacionales",
    "Memorias y lógica programable",
    "Circuitos secuenciales",
)
# (código, nombre, peso, unidad)
FORMULA_LIENZO = tuple(
    (f"P1U{u}", f"Práctica calificada 1 · Unidad {u}", 25, u) for u in range(1, 5)
)
FORMULA_GENERAL = (
    ("P1U1", "Práctica calificada 1 · Unidad 1", 15, 1),
    ("P1U2", "Práctica calificada 1 · Unidad 2", 15, 2),
    ("EP", "Examen parcial", 20, 2),
    ("P1U3", "Práctica calificada 1 · Unidad 3", 15, 3),
    ("P1U4", "Práctica calificada 1 · Unidad 4", 15, 4),
    ("EF", "Examen final", 20, 4),
)

# Material: temas por semana de las secciones del lienzo ("" = semana sin tema).
TEMAS = {
    "ISEE501": (
        "Introducción a los costos",
        "Elementos del costo",
        "Costeo por órdenes",
        "",
        "Costeo por procesos",
        "Costos conjuntos",
        "Costeo ABC",
        "",
        "Punto de equilibrio",
        "Costo-volumen-utilidad",
        "Presupuesto de ventas",
        "",
        "Presupuesto de producción",
        "Presupuesto maestro",
        "Flujo de caja proyectado",
        "",
    ),
    "ISEE502": (
        "Modelos de programación lineal",
        "Método gráfico",
        "Método símplex",
        "",
        "Dualidad",
        "Análisis de sensibilidad",
        "Problema de transporte",
        "",
        "Problema de asignación",
        "Modelos de redes",
        "CPM y PERT",
        "",
        "Teoría de colas",
        "Colas con un servidor",
        "Simulación de Montecarlo",
        "",
    ),
    "ISEE503": (
        "HTTP y arquitectura REST",
        "Node.js",
        "Express y rutas",
        "",
        "Acceso a datos con ORM",
        "Validación de datos",
        "Autenticación con JWT",
        "",
        "Pruebas de API",
        "Despliegue",
        "WebSockets",
        "",
        "Autorización por roles",
        "APIs REST con autenticación",
        "Seguridad web",
        "",
    ),
    "ISEE504": (
        "Sistemas numéricos y códigos",
        "Álgebra de Boole",
        "Compuertas lógicas y mapas de Karnaugh",
        "",
        "Sumadores y restadores",
        "Multiplexores y demultiplexores",
        "Decodificadores y codificadores",
        "",
        "Memorias ROM y RAM",
        "Dispositivos lógicos programables",
        "Diseño con VHDL",
        "",
        "Latches y flip-flops",
        "Contadores y registros",
        "Máquinas de estado",
        "",
    ),
    "ISEE505": (
        "Arquitectura de un SGBD",
        "Almacenamiento e índices",
        "Optimización de consultas",
        "",
        "Procedimientos almacenados",
        "Disparadores",
        "Vistas materializadas",
        "",
        "Bases de datos distribuidas",
        "Replicación",
        "Bases de datos NoSQL",
        "",
        "Transacciones",
        "Transacciones y concurrencia",
        "Recuperación ante fallos",
        "",
    ),
    "ISEE302": (
        "Oscilaciones",
        "Movimiento armónico amortiguado",
        "Ondas mecánicas",
        "",
        "Sonido",
        "Fluidos en reposo",
        "Dinámica de fluidos",
        "",
        "Temperatura y dilatación",
        "Calor y primera ley",
        "Gases ideales",
        "",
        "Segunda ley de la termodinámica",
        "Máquinas térmicas",
        "Entropía",
        "",
    ),
}
# Material: enlaces del lienzo, curso → (semana, título).
ENLACES = {"ISEE504": (1, "Repositorio de ejemplos")}
