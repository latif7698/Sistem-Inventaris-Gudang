"""Run with pg_virtualenv -t venv/bin/python -m tests.atomic_inventory_postgres."""
import os
import secrets
import subprocess
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text


def setup_postgres(revision="head"):
    if not os.environ.get("PG_CLUSTER_CONF_ROOT"):
        raise RuntimeError("Run under pg_virtualenv -t")
    database = "atomic_inventory_" + uuid4().hex
    subprocess.run(["createdb", database], check=True)
    os.environ.update(
        DB_HOST=os.environ["PGHOST"], DB_PORT=os.environ["PGPORT"],
        DB_USER=os.environ["PGUSER"], DB_PASS=os.environ["PGPASSWORD"], DB_NAME=database,
        DATABASE_URL="", REDIS_URL="redis://127.0.0.1:1/0", SECRET_KEY=secrets.token_hex(32),
    )
    command.upgrade(Config("alembic.ini"), revision)


def main():
    setup_postgres()
    from app.db.session import engine
    from app.main import app

    def snapshot():
        with engine.connect() as reader:
            items = reader.execute(text("SELECT name, stock, is_deleted FROM inventory ORDER BY id")).all()
            history = reader.execute(text(
                "SELECT transaction_type, stock_before, stock_after, delta FROM transactions ORDER BY id"
            )).all()
        return items, history

    with (patch("app.services.auth_limit.client.eval", return_value=0),
          TestClient(app, raise_server_exceptions=False) as client,
          patch("app.api.inventory.send_notification_email.delay") as enqueue,
          patch("app.api.inventory.clear_inventory_cache") as inventory_cache,
          patch("app.api.stock.clear_inventory_cache") as stock_cache):
        assert client.post("/register", json={"username": "tester", "password": "test-only"}).is_success
        token = client.post("/login", data={"username": "tester", "password": "test-only"}).json()["access_token"]
        client.headers.update({"Authorization": "Bearer " + token})

        observed_at_enqueue = []

        def queue_unavailable(*args):
            observed_at_enqueue.append(snapshot())
            raise ConnectionError("queue unavailable")

        enqueue.side_effect = queue_unavailable
        item = {"name": "First", "price": 10, "stock": 4}
        path = "/inventory/{item_id}"
        operations = [
            ("POST", "/inventory/", item, [("IN", 0, 4, 4)], ("First", 4, False)),
            ("PUT", path, dict(item, name="Second", stock=2),
             [("UPDATE", 4, 4, 0), ("OUT", 4, 2, -2)], ("Second", 2, False)),
            ("PUT", path + "/stock", {"new_stock": 3}, [("IN", 2, 3, 1)], ("Second", 3, False)),
            ("PATCH", path + "/stock", {"type": "OUT", "amount": 2}, [("OUT", 3, 1, -2)], ("Second", 1, False)),
            ("DELETE", path, None, [("SOFT_DELETE", 1, 1, 0)], ("Second", 1, True)),
            ("PUT", path + "/restore", None, [("RESTORE", 1, 1, 0)], ("Second", 1, False)),
        ]
        for method, url, body, records, expected_item in operations:
            if method != "POST":
                url = url.format(item_id=item_id)
            before = snapshot()
            for mock in (inventory_cache, stock_cache, enqueue):
                mock.reset_mock()
            # Reject the last required record, even when an earlier one is valid.
            with engine.begin() as conn:
                conn.exec_driver_sql(
                    f"ALTER TABLE transactions ADD CONSTRAINT reject_test_history CHECK (transaction_type <> '{records[-1][0]}') NOT VALID"
                )
            assert client.request(method, url, json=body).status_code == 500
            assert snapshot() == before
            for mock in (inventory_cache, stock_cache, enqueue):
                mock.assert_not_called()
            with engine.begin() as conn:
                conn.exec_driver_sql("ALTER TABLE transactions DROP CONSTRAINT reject_test_history")
            response = client.request(method, url, json=body)
            assert response.is_success
            assert snapshot() == ([expected_item], before[1] + records)
            if method == "POST":
                item_id = response.json()["id"]
                enqueue.assert_called_once()
                assert observed_at_enqueue == [([expected_item], records)]


if __name__ == "__main__":
    main()
