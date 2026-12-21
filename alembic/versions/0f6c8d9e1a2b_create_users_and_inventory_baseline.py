"""Create users and inventory before the existing stock log migration.

Revision ID: 0f6c8d9e1a2b
Revises:
"""

from alembic import op
import sqlalchemy as sa


revision = "0f6c8d9e1a2b"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(length=50)),
        sa.Column("hashed_password", sa.String(length=255)),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "inventory",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("stock", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(length=1000)),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("image_url", sa.String()),
    )
    op.create_index("ix_inventory_id", "inventory", ["id"])
    op.create_index("idx_inventory_name", "inventory", ["name"])
    op.create_index(
        "idx_inventory_name_trgm",
        "inventory",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("idx_inventory_name_trgm", table_name="inventory")
    op.drop_index("idx_inventory_name", table_name="inventory")
    op.drop_index("ix_inventory_id", table_name="inventory")
    op.drop_table("inventory")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")
    # pg_trgm may have existed before this baseline and can be shared.
