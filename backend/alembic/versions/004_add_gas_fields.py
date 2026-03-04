"""Add gas invoice fields (total_consumption_mwh, currency)."""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("total_consumption_mwh", sa.Numeric(14, 3), nullable=True))
    op.add_column("invoices", sa.Column("currency", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "currency")
    op.drop_column("invoices", "total_consumption_mwh")
