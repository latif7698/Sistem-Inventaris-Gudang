"""Verify sequence repair on an empty database and after a legacy import."""
from tests.atomic_inventory_postgres import setup_postgres


def main():
    setup_postgres()
    from app.db.session import engine
    from scripts.fix_db import fix_sequence

    def insert_item():
        with engine.begin() as connection:
            return connection.exec_driver_sql(
                "INSERT INTO inventory (name, stock, price) VALUES ('test', 0, 1) RETURNING id"
            ).scalar_one()

    fix_sequence()
    assert insert_item() == 1
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO inventory (id,name,stock,price) VALUES (100,'import',0,1)")
    fix_sequence()
    assert insert_item() == 101
    with engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM inventory WHERE id=101")
    fix_sequence()
    assert insert_item() == 102


if __name__ == "__main__":
    main()
