"""Add billing_period and billing_date columns for gas invoices."""
from alembic import op
import sqlalchemy as sa

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("billing_period", sa.String(32), nullable=True))
    op.add_column("invoices", sa.Column("billing_date", sa.Date, nullable=True))


def downgrade() -> None:
    op.drop_column("invoices", "billing_date")
    op.drop_column("invoices", "billing_period")
