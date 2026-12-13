from datetime import date, datetime

from sqlalchemy import CHAR, CheckConstraint, ForeignKey, Identity, Integer
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

_MONTO = "monto_centimos >= 0"


class ConceptoPago(Base):
    __tablename__ = "concepto_pago"
    __table_args__ = (CheckConstraint(_MONTO, name="monto_no_negativo"),)

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nombre: Mapped[str] = mapped_column(unique=True)
    monto_centimos: Mapped[int] = mapped_column(Integer)
    moneda: Mapped[str] = mapped_column(CHAR(3))


class Deuda(Base):
    __tablename__ = "deuda"
    __table_args__ = (
        CheckConstraint(_MONTO, name="monto_no_negativo"),
        CheckConstraint("vence_el >= emitida_el", name="vence_tras_emision"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    persona_id: Mapped[int] = mapped_column(ForeignKey("persona.id"))
    concepto_id: Mapped[int] = mapped_column(ForeignKey("concepto_pago.id"))
    periodo_id: Mapped[int | None] = mapped_column(ForeignKey("periodo.id"))
    codigo_pago: Mapped[str] = mapped_column(unique=True)
    # Precio al emitirla: el del concepto puede cambiar después.
    monto_centimos: Mapped[int] = mapped_column(Integer)
    moneda: Mapped[str] = mapped_column(CHAR(3))
    emitida_el: Mapped[date]
    vence_el: Mapped[date]
    # La última página de pago abierta en Stripe.
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(unique=True)


class Pago(Base):
    __tablename__ = "pago"
    __table_args__ = (
        CheckConstraint(_MONTO, name="monto_no_negativo"),
        # Los estados del PaymentIntent de Stripe.
        CheckConstraint(
            "estado IN ('requires_payment_method', 'requires_confirmation', "
            "'requires_action', 'processing', 'requires_capture', 'canceled', "
            "'succeeded')",
            name="estado",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    deuda_id: Mapped[int] = mapped_column(ForeignKey("deuda.id"))
    # Nulo en los pagos del seed, que no pasaron por Stripe.
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(unique=True)
    estado: Mapped[str]
    monto_centimos: Mapped[int] = mapped_column(Integer)  # lo que cobró Stripe
    moneda: Mapped[str] = mapped_column(CHAR(3))
    recibo: Mapped[str | None] = mapped_column(unique=True)
    pagado_en: Mapped[datetime | None]
