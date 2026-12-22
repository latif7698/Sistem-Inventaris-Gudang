"""Advance the inventory ID sequence after an import with explicit IDs."""
from sqlalchemy import text

from app.db.session import SessionLocal


def fix_sequence():
    with SessionLocal.begin() as db:
        db.execute(text("LOCK TABLE inventory IN SHARE ROW EXCLUSIVE MODE"))
        db.execute(text("""
            SELECT setval('inventory_id_seq', highest_id)
            FROM (SELECT max(id) AS highest_id FROM inventory) AS items, inventory_id_seq
            WHERE highest_id > last_value OR (highest_id = last_value AND NOT is_called)
        """))


if __name__ == "__main__":
    fix_sequence()
