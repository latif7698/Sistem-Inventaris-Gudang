"""Exercise two independent registrations at the PostgreSQL INSERT boundary."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import event, text

from tests.atomic_inventory_postgres import setup_postgres


def main():
    setup_postgres()
    from app.db.session import engine
    from app.main import app

    ready = Barrier(2)

    @event.listens_for(engine, "before_cursor_execute")
    def synchronize(connection, cursor, statement, parameters, context, executemany):
        if statement.startswith("INSERT INTO users"):
            ready.wait(timeout=10)

    payload = {"username": "same-user", "password": "test-only"}
    with (patch("app.services.auth_limit.client.eval", return_value=0),
          TestClient(app) as client, ThreadPoolExecutor(2) as pool):
        requests = [pool.submit(client.post, "/register", json=payload) for _ in range(2)]
        assert sorted(request.result().status_code for request in requests) == [201, 409]
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM users")) == 1


if __name__ == "__main__":
    main()
