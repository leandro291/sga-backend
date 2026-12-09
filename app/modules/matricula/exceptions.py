class SinPeriodo(Exception):
    """No hay un periodo que empiece después de hoy, con su plazo de matrícula."""


class MatriculaCompletada(Exception):
    """La matrícula del periodo ya no es un borrador."""


class SeccionInvalida(Exception):
    """Una sección que no se puede elegir; el mensaje dice por qué."""


class SinCupo(Exception):
    """La sección o el grupo elegido ya está lleno; el mensaje dice cuál."""


class MatriculaConcurrente(Exception):
    """Otra matrícula chocó con esta al guardar (número o estudiante y periodo)."""


class NoSePuedeMatricular(Exception):
    """El borrador no cumple las reglas; el mensaje lista todos los motivos."""


class SinMatriculaCompletada(Exception):
    """Sin periodo en curso, sin matrícula o en borrador: no hay constancia."""
