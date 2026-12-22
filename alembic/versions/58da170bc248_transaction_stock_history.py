"""Store observed stock changes without inferring legacy balances."""
from alembic import op
import sqlalchemy as sa

revision = "58da170bc248"
down_revision = "7b3e1f6c9a42"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("stock_before", "stock_after", "delta"):
        op.add_column("transactions", sa.Column(name, sa.Integer(), nullable=True))


def downgrade():
    for name in ("delta", "stock_after", "stock_before"):
        op.drop_column("transactions", name)
