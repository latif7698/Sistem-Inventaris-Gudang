import pytest

from app.core.config import get_database_url, get_redis_url


def test_database_config_uses_components_and_escapes_password(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "warehouse")
    monkeypatch.setenv("DB_PASS", "special@:/value")
    monkeypatch.setenv("DB_NAME", "inventory")

    url = get_database_url()
    assert url.host == "db"
    assert url.port == 5432
    assert url.username == "warehouse"
    assert url.password == "special@:/value"
    assert url.database == "inventory"


def test_legacy_database_url_is_rejected(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    with pytest.raises(RuntimeError, match="DATABASE_URL is no longer supported"):
        get_database_url()


def test_redis_url_is_shared_contract(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://redis_server:6379/0")
    assert get_redis_url() == "redis://redis_server:6379/0"
