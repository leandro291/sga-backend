"""baja tope de material a 10 MB

El tope de `raw` en el plan Free de Cloudinary es 10 485 760 bytes. El CHECK cambia
de nombre porque `checkconstraint_byname` solo compara nombres.

Revision ID: 9083c8378926
Revises: 964c389c13af
Create Date: 2026-12-08 16:36:48.779842

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9083c8378926"
down_revision: str | Sequence[str] | None = "964c389c13af"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(op.f("ck_material_bytes_max_50_mb"), "material", type_="check")
    op.create_check_constraint(
        op.f("ck_material_bytes_max_10_mb"), "material", "bytes <= 10485760"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("ck_material_bytes_max_10_mb"), "material", type_="check")
    op.create_check_constraint(
        op.f("ck_material_bytes_max_50_mb"), "material", "bytes <= 52428800"
    )
