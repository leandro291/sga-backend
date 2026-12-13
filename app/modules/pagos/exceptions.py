class PagosNoConfigurados(Exception):
    """Sin claves de prueba de Stripe."""


class DeudaNoEncontrada(Exception):
    """La deuda no existe o no es de quien la pide."""


class DeudaPagada(Exception):
    """La deuda ya tiene un pago `succeeded`."""


class PagoEnConfirmacion(Exception):
    """Stripe ya cobró y su aviso aún no llega."""


class SinConceptoDeMatricula(Exception):
    """No existe el concepto «Derecho de matrícula»: no hay con qué emitir la deuda."""
