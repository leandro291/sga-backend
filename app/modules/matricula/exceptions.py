from datetime import date


class SinPeriodo(Exception):
    """No hay un periodo que empiece después de hoy, con su plazo de matrícula."""


class MatriculaCompletada(Exception):
    """La matrícula del periodo ya no es un borrador."""


class MatriculaCongelada(Exception):
    """Su matrícula del periodo en curso sigue abierta: no puede matricular otro."""

    def __init__(self, periodo: str, desde: date) -> None:
        super().__init__(
            f"Aún no puedes matricularte en el siguiente periodo: tu matrícula "
            f"{periodo} sigue en curso. Se habilita el {desde:%d/%m/%Y}, cuando se "
            f"cierren las actas."
        )


class SeccionInvalida(Exception):
    """Una sección que no se puede elegir; el mensaje dice por qué."""


class SinCupo(Exception):
    """La sección o el grupo elegido ya está lleno; el mensaje dice cuál."""


class MatriculaConcurrente(Exception):
    """Otra matrícula chocó con esta al guardar (número o estudiante y periodo)."""


class NoSePuedeMatricular(Exception):
    """El borrador no cumple las reglas; el mensaje lista todos los motivos."""


class SinMatriculaCompletada(Exception):
    """Periodo inexistente, sin matrícula o en borrador: no hay constancia."""


class SinCodigoLibre(Exception):
    """Ya no quedan números de código de estudiante libres para ese año."""
