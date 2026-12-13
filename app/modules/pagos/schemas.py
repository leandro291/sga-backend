from datetime import date

from pydantic import BaseModel


class DeudaPendiente(BaseModel):
    id: int
    concepto: str
    periodo: str | None
    emitida_el: date
    vence_el: date
    dias_para_vencer: int  # negativo si ya venció
    monto_centimos: int
    codigo_pago: str


class PagoHecho(BaseModel):
    fecha: date
    concepto: str
    periodo: str | None
    recibo: str
    monto_centimos: int


class DeudaEstudiante(BaseModel):
    """Lo que debe (por vencimiento) y lo que pagó (del más reciente al más antiguo)."""

    deuda_pendiente: bool
    pendientes: list[DeudaPendiente]
    pagos: list[PagoHecho]


class EnlaceDePago(BaseModel):
    url: str  # la página de pago de Stripe
