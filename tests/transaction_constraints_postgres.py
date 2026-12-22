"""Check legacy preflight, direct SQL writes and reversible audit constraints."""
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from tests.atomic_inventory_postgres import setup_postgres


def main():
    previous = "58da170bc248"
    setup_postgres(previous)
    from app.db.session import engine

    config = Config("alembic.ini")
    with engine.begin() as connection:
        connection.exec_driver_sql("INSERT INTO transactions (id, quantity) VALUES (10, 0)")
    try:
        command.upgrade(config, "head")
    except RuntimeError as error:
        assert "1 invalid audit rows, sample IDs [10]" in str(error)
    else:
        raise AssertionError("Accepted invalid legacy audit")
    with engine.begin() as connection:
        assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == previous
        assert connection.exec_driver_sql("SELECT quantity FROM transactions WHERE id=10").scalar_one() == 0
        connection.exec_driver_sql("DELETE FROM transactions WHERE id=10")
        connection.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
        connection.exec_driver_sql("INSERT INTO inventory (id,name,stock,price) VALUES (1,'test',1,1)")
        connection.exec_driver_sql("""
            INSERT INTO transactions (id,item_id,user_id,transaction_type,quantity)
            VALUES (11,1,1,'IN',1)
        """)
    command.upgrade(config, "head")
    command.check(config)
    with engine.begin() as connection:
        for expression in ("item_id=NULL", "user_id=NULL", "timestamp=NULL", "transaction_type=NULL",
                           "transaction_type='UNKNOWN'", "quantity=NULL", "quantity=0", "quantity=-1"):
            try:
                with connection.begin_nested():
                    connection.exec_driver_sql(f"UPDATE transactions SET {expression} WHERE id=11")
            except IntegrityError:
                continue
            raise AssertionError(f"Accepted {expression}")
    command.downgrade(config, previous)
    with engine.begin() as connection:
        connection.exec_driver_sql("UPDATE transactions SET quantity=0, transaction_type=NULL WHERE id=11")


if __name__ == "__main__":
    main()
