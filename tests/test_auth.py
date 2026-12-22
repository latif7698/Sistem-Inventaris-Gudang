def test_register_user(client):
    response = client.post(
        "/register",
        json={"username": "tester_latif", "password": "passwordrahasia"}
    )
    assert response.status_code == 201
    assert response.json()["username"] == "tester_latif"

def test_register_duplicate_user(client):
    client.post("/register", json={"username": "duplicate_user", "password": "password123"})
    response = client.post("/register", json={"username": "duplicate_user", "password": "password123"})
    assert response.status_code == 400
    assert "already registered" in response.json()["detail"].lower()

def test_login_user(client, db):
    from app.core.security import get_password_hash
    from app.db.models import UserDB

    assert client.post("/register", json={"username": "tester_login", "password": "123"}).status_code == 422
    db.add(UserDB(username="tester_login", hashed_password=get_password_hash("123")))
    db.commit()

    response = client.post(
        "/login",
        data={"username": "tester_login", "password": "123"}
    )

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"

def test_login_wrong_password(client):
    client.post("/register", json={"username": "user_wrong_pass", "password": "correct_pass"})
    response = client.post("/login", data={"username": "user_wrong_pass", "password": "wrong_password"})
    assert response.status_code == 401
    assert "incorrect" in response.json()["detail"].lower() or "password" in response.json()["detail"].lower()


def test_both_auth_routes_enforce_limit_and_outage(client, monkeypatch, db):
    from redis.exceptions import ConnectionError
    from app.services import auth_limit
    from app.db.models import UserDB

    payload = {"username": "quota_test", "password": "12345678"}
    def blocked(*args):
        return 7

    def offline(*args):
        raise ConnectionError()

    for handler, status in ((blocked, 429), (offline, 503)):
        monkeypatch.setattr(auth_limit.client, "eval", handler)
        register = client.post("/register", json=payload)
        login = client.post("/login", data=payload)
        assert register.status_code == login.status_code == status
        assert register.json() == login.json()
        if status == 429:
            assert register.headers["Retry-After"] == login.headers["Retry-After"] == "7"
    assert db.query(UserDB).count() == 0
    monkeypatch.setattr(auth_limit.client, "eval", lambda *args: 0)
    assert client.post("/register", json={**payload, "password": "1234567"}).status_code == 422
    assert client.post("/register", json=payload).status_code == 201
