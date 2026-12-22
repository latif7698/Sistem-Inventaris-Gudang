import socket

import pytest

from app.services import inventory_support
from app.db.session import SessionLocal
from app.tasks.worker import celery_app
from tests.conftest import engine as test_engine


def test_services_are_isolated():
    assert test_engine.dialect.name == "sqlite"
    assert SessionLocal.kw["bind"] is test_engine
    assert inventory_support.redis_client is None
    assert celery_app.conf.broker_url == "memory://"
    assert celery_app.conf.result_backend == "cache+memory://"

    with pytest.raises(AssertionError, match="must not open network"):
        socket.create_connection(("127.0.0.1", 1), timeout=0.1)

