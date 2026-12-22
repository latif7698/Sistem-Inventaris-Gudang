"""Validate existing audit rows before enforcing the transaction contract."""
from alembic import op
import sqlalchemy as sa

revision = "b6e18cd19372"
down_revision = "58da170bc248"
branch_labels = None
depends_on = None

REQUIRED = ("item_id", "user_id", "transaction_type", "timestamp", "quantity")
VALID_TYPE = "transaction_type IN ('IN','OUT','CREATE','UPDATE','SOFT_DELETE','RESTORE')"


def upgrade():
    op.execute("LOCK TABLE transactions IN ACCESS EXCLUSIVE MODE")
    invalid = " OR ".join([f"{column} IS NULL" for column in REQUIRED] +
                          [f"NOT ({VALID_TYPE})", "quantity <= 0"])
    rows = op.get_bind().execute(sa.text(
        f"SELECT id, count(*) OVER () FROM transactions WHERE {invalid} ORDER BY id LIMIT 10"
    )).all()
    if rows:
        raise RuntimeError(
            f"transactions: {rows[0][1]} invalid audit rows, sample IDs {[row.id for row in rows]}. "
            f"Required columns: {', '.join(REQUIRED)}; expected {VALID_TYPE} and quantity > 0. "
            "Review legacy data explicitly before retrying."
        )
    for column in REQUIRED:
        op.alter_column("transactions", column, nullable=False)
    op.create_check_constraint("ck_transactions_valid_type", "transactions", VALID_TYPE)
    op.create_check_constraint("ck_transactions_positive_quantity", "transactions", "quantity > 0")


def downgrade():
    for name in ("ck_transactions_positive_quantity", "ck_transactions_valid_type"):
        op.drop_constraint(name, "transactions", type_="check")
    for column in REQUIRED:
        op.alter_column("transactions", column, nullable=True)
