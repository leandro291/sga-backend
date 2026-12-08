class SinPermiso(Exception):
    """La sección no existe o no es del docente."""


class MaterialDuplicado(Exception):
    """Ya hay un material con ese título en la semana, o la sección ya tiene sílabo."""


class ArchivoInvalido(Exception):
    """Formato, firma, tamaño o datos del material que no se aceptan."""


class SubidaFallida(Exception):
    """Cloudinary no recibió el archivo."""
