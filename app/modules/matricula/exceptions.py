class SinPeriodo(Exception):
    """No hay un periodo que empiece después de hoy, con su plazo de matrícula."""


class MatriculaCompletada(Exception):
    """La matrícula del periodo ya no es un borrador."""


class SeccionInvalida(Exception):
    """Una sección que no se puede elegir; el mensaje dice por qué."""
