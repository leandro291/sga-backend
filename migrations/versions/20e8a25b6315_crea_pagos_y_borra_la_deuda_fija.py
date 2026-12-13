"""crea pagos y borra la deuda fija

Revision ID: 20e8a25b6315
Revises: 9083c8378926
Create Date: 2026-12-13 09:53:59.881325

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20e8a25b6315"
down_revision: str | Sequence[str] | None = "9083c8378926"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "concepto_pago",
        sa.Column("id", sa.BIGINT(), sa.Identity(always=True), nullable=False),
        sa.Column("nombre", sa.String(), nullable=False),
        sa.Column("monto_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False),
        sa.CheckConstraint(
            "monto_centimos >= 0", name=op.f("ck_concepto_pago_monto_no_negativo")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_concepto_pago")),
        sa.UniqueConstraint("nombre", name=op.f("uq_concepto_pago_nombre")),
    )
    op.create_table(
        "deuda",
        sa.Column("id", sa.BIGINT(), sa.Identity(always=True), nullable=False),
        sa.Column("persona_id", sa.BIGINT(), nullable=False),
        sa.Column("concepto_id", sa.BIGINT(), nullable=False),
        sa.Column("periodo_id", sa.BIGINT(), nullable=True),
        sa.Column("codigo_pago", sa.String(), nullable=False),
        sa.Column("monto_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False),
        sa.Column("emitida_el", sa.Date(), nullable=False),
        sa.Column("vence_el", sa.Date(), nullable=False),
        sa.Column("stripe_checkout_session_id", sa.String(), nullable=True),
        sa.CheckConstraint(
            "monto_centimos >= 0", name=op.f("ck_deuda_monto_no_negativo")
        ),
        sa.CheckConstraint(
            "vence_el >= emitida_el", name=op.f("ck_deuda_vence_tras_emision")
        ),
        sa.ForeignKeyConstraint(
            ["concepto_id"],
            ["concepto_pago.id"],
            name=op.f("fk_deuda_concepto_id_concepto_pago"),
        ),
        sa.ForeignKeyConstraint(
            ["periodo_id"], ["periodo.id"], name=op.f("fk_deuda_periodo_id_periodo")
        ),
        sa.ForeignKeyConstraint(
            ["persona_id"], ["persona.id"], name=op.f("fk_deuda_persona_id_persona")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deuda")),
        sa.UniqueConstraint("codigo_pago", name=op.f("uq_deuda_codigo_pago")),
        sa.UniqueConstraint(
            "stripe_checkout_session_id",
            name=op.f("uq_deuda_stripe_checkout_session_id"),
        ),
    )
    op.create_table(
        "pago",
        sa.Column("id", sa.BIGINT(), sa.Identity(always=True), nullable=False),
        sa.Column("deuda_id", sa.BIGINT(), nullable=False),
        sa.Column("stripe_payment_intent_id", sa.String(), nullable=True),
        sa.Column("estado", sa.String(), nullable=False),
        sa.Column("monto_centimos", sa.Integer(), nullable=False),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False),
        sa.Column("recibo", sa.String(), nullable=True),
        sa.Column("pagado_en", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint(
            "estado IN ('requires_payment_method', 'requires_confirmation', 'requires_action', 'processing', 'requires_capture', 'canceled', 'succeeded')",
            name=op.f("ck_pago_estado"),
        ),
        sa.CheckConstraint(
            "monto_centimos >= 0", name=op.f("ck_pago_monto_no_negativo")
        ),
        sa.ForeignKeyConstraint(
            ["deuda_id"], ["deuda.id"], name=op.f("fk_pago_deuda_id_deuda")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pago")),
        sa.UniqueConstraint("recibo", name=op.f("uq_pago_recibo")),
        sa.UniqueConstraint(
            "stripe_payment_intent_id", name=op.f("uq_pago_stripe_payment_intent_id")
        ),
    )
    op.add_column(
        "persona", sa.Column("stripe_customer_id", sa.String(), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_persona_stripe_customer_id"), "persona", ["stripe_customer_id"]
    )
    op.drop_column("estudiante", "deuda_pendiente")  # ahora se calcula


def downgrade() -> None:
    """Downgrade schema."""
    # La columna vuelve con lo que digan las deudas, antes de borrarlas.
    op.add_column(
        "estudiante",
        sa.Column(
            "deuda_pendiente", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.execute(
        "UPDATE estudiante e SET deuda_pendiente = true WHERE EXISTS ("
        "SELECT 1 FROM deuda d WHERE d.persona_id = e.persona_id AND NOT EXISTS ("
        "SELECT 1 FROM pago p WHERE p.deuda_id = d.id AND p.estado = 'succeeded'))"
    )
    op.alter_column("estudiante", "deuda_pendiente", server_default=None)
    op.drop_constraint(op.f("uq_persona_stripe_customer_id"), "persona", type_="unique")
    op.drop_column("persona", "stripe_customer_id")
    op.drop_table("pago")
    op.drop_table("deuda")
    op.drop_table("concepto_pago")
