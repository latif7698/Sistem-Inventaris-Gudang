"""Run with pg_virtualenv -t venv/bin/python -m tests.concurrent_stock_postgres."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.atomic_inventory_postgres import setup_postgres


def main():
    setup_postgres()
    from app.db.session import engine
    from app.main import app

    with (patch("app.services.auth_limit.client.eval", return_value=0),
          TestClient(app) as client, patch("app.api.inventory.send_notification_email.delay"),
          patch("app.api.inventory.clear_inventory_cache"), patch("app.api.stock.clear_inventory_cache")):
        assert client.post("/register", json={"username": "tester", "password": "test-only"}).is_success
        token = client.post("/login", data={"username": "tester", "password": "test-only"}).json()["access_token"]
        client.headers.update({"Authorization": "Bearer " + token})

        def race(requests):
            item = {"name": "Concurrent", "stock": 10, "price": 1}
            created = client.post("/inventory/", json=item)
            assert created.status_code == 201
            item_id = created.json()["id"]
            path = f"/inventory/{item_id}"
            with ThreadPoolExecutor(len(requests)) as pool, engine.begin() as gate:
                gate.exec_driver_sql("SELECT id FROM inventory WHERE id=%s FOR UPDATE", (item_id,))
                pending = [pool.submit(client.request, method, path + suffix, json=body)
                           for method, suffix, body in requests]
                deadline = monotonic() + 10
                while True:
                    # Count distinct waiting backends. Refresh statistics within the gate transaction.
                    gate.exec_driver_sql("SELECT pg_stat_clear_snapshot()")
                    waiting = gate.exec_driver_sql("""
                        SELECT count(*) FROM pg_stat_activity
                        WHERE datname = current_database() AND wait_event_type = 'Lock'
                          AND query ILIKE 'SELECT%%FOR UPDATE%%'
                    """).scalar_one()
                    if waiting == len(requests):
                        break
                    assert monotonic() < deadline, f"Only {waiting} writers blocked on the row lock"
                    sleep(0.02)
                gate.commit()
                statuses = sorted(f.result(timeout=10).status_code for f in pending)
            stock = client.get(path).json()["stock"]
            audit = list(reversed(client.get(f"/transactions/item/{item_id}").json()))
            assert audit[0]["stock_after"] == 10
            balance = 10
            for row in audit[1:]:
                assert row["stock_before"] == balance
                balance += row["delta"]
                assert row["stock_after"] == balance
                assert row["quantity"] == abs(row["delta"])
                assert row["transaction_type"] == ("IN" if row["delta"] > 0 else "OUT")
            assert balance == stock
            return statuses, stock, audit[1:]

        out = ("PATCH", "/stock", {"type": "OUT", "amount": 7})
        statuses, stock, rows = race([out, out])
        assert (statuses, stock, [r["delta"] for r in rows]) == ([200, 400], 3, [-7])

        incoming = ("PATCH", "/stock", {"type": "IN", "amount": 3})
        statuses, stock, rows = race([incoming] * 5)
        assert (statuses, stock, [r["delta"] for r in rows]) == ([200] * 5, 25, [3] * 5)

        statuses, stock, rows = race([
            ("PUT", "/stock", {"new_stock": 17}),
            ("PUT", "", {"name": "Concurrent", "price": 1, "stock": 4}),
        ])
        assert statuses == [200, 200]
        assert sorted(r["stock_after"] for r in rows) == [4, 17]
        assert stock == rows[-1]["stock_after"]


if __name__ == "__main__":
    main()
