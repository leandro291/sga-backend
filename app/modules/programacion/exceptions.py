class SinPermiso(Exception):
    """La sección no existe o no es del docente."""


class MaterialDuplicado(Exception):
    """Ya hay un material con ese título en la semana (o dos sílabos a la vez)."""


class ArchivoInvalido(Exception):
    """Formato, firma, tamaño, título, dirección o acción que no se aceptan."""


class SubidaFallida(Exception):
    """Cloudinary no recibió el archivo."""
