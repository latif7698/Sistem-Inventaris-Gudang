import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.main import app


@pytest.mark.parametrize(
    "value",
    [None, "", "   ", "fallback_rahasia_lokal", "replace-with-a-long-random-secret"],
)
def test_invalid_secret_rejects_startup(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("SECRET_KEY", value)

    with pytest.raises(RuntimeError) as error:
        with TestClient(app):
            pass

    assert str(error.value) == "SECRET_KEY must be set to a non-placeholder value"


def test_valid_secret_signs_and_verifies_jwt(client):
    token = security.create_acces_token({"sub": "test_user"})
    assert security.verify_token(token) == "test_user"
