"""Reject negative stock and nonpositive physical stock log amounts.

Revision ID: 7b3e1f6c9a42
Revises: ccad41b63c9c
"""

from alembic import op
import sqlalchemy as sa


revision = "7b3e1f6c9a42"
down_revision = "ccad41b63c9c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    op.execute("LOCK TABLE inventory, stock_logs IN SHARE ROW EXCLUSIVE MODE")

    bad_stock = bind.execute(sa.text(
        "SELECT id FROM inventory WHERE stock IS NULL OR stock < 0 ORDER BY id LIMIT 10"
    )).scalars().all()
    bad_logs = bind.execute(sa.text(
        "SELECT id FROM stock_logs WHERE log_type IN ('IN', 'OUT') "
        "AND (change_amount IS NULL OR change_amount <= 0) ORDER BY id LIMIT 10"
    )).scalars().all()

    problems = []
    if bad_stock:
        count = bind.execute(sa.text(
            "SELECT count(*) FROM inventory WHERE stock IS NULL OR stock < 0"
        )).scalar_one()
        problems.append(f"inventory.stock: {count} NULL/negative rows, sample IDs {bad_stock}")
    if bad_logs:
        count = bind.execute(sa.text(
            "SELECT count(*) FROM stock_logs WHERE log_type IN ('IN', 'OUT') "
            "AND (change_amount IS NULL OR change_amount <= 0)"
        )).scalar_one()
        problems.append(f"stock_logs.change_amount: {count} nonpositive/NULL IN/OUT rows, sample IDs {bad_logs}")
    if problems:
        raise RuntimeError("Cannot add stock constraints; repair these rows first: " + "; ".join(problems))

    op.alter_column("inventory", "stock", existing_type=sa.Integer(), nullable=False)
    op.create_check_constraint("ck_inventory_stock_nonnegative", "inventory", "stock >= 0")
    op.create_check_constraint(
        "ck_stock_logs_physical_amount_positive",
        "stock_logs",
        "log_type IS NULL OR log_type NOT IN ('IN', 'OUT') "
        "OR (change_amount IS NOT NULL AND change_amount > 0)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_stock_logs_physical_amount_positive", "stock_logs", type_="check")
    op.drop_constraint("ck_inventory_stock_nonnegative", "inventory", type_="check")
