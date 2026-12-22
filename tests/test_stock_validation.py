from app.api import inventory


def test_create_rejects_invalid_stock_and_accepts_zero(client, monkeypatch):
    monkeypatch.setattr(inventory.send_notification_email, "delay", lambda *_: None)
    client.post("/register", json={"username": "stock_create", "password": "password123"})
    token = client.post("/login", data={"username": "stock_create", "password": "password123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    for stock in (-1, 1.5, 1.0, True, "2"):
        response = client.post("/inventory/", json={"name": "Test item", "price": 10, "stock": stock}, headers=headers)
        assert response.status_code == 422
        assert client.get("/inventory/", headers=headers).json() == []
        assert client.get("/transactions/", headers=headers).json() == []

    response = client.post("/inventory/", json={"name": "Test item", "price": 10, "stock": 0}, headers=headers)
    assert response.status_code == 201
    assert response.json()["stock"] == 0


def test_stock_writes_reject_invalid_values_without_changing_history(client, monkeypatch):
    monkeypatch.setattr(inventory.send_notification_email, "delay", lambda *_: None)
    client.post("/register", json={"username": "stock_update", "password": "password123"})
    token = client.post("/login", data={"username": "stock_update", "password": "password123"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/inventory/", json={"name": "Test item", "price": 10, "stock": 2}, headers=headers)
    assert response.status_code == 201
    item_id = response.json()["id"]

    def snapshot():
        return (
            client.get(f"/inventory/{item_id}", headers=headers).json()["stock"],
            len(client.get(f"/transactions/item/{item_id}", headers=headers).json()),
            len(client.get(f"/inventory/{item_id}/logs", headers=headers).json()),
        )

    for stock in (-1, 1.5, 1.0, True, "2"):
        before = snapshot()
        response = client.put(f"/inventory/{item_id}", json={"name": "Test item", "price": 10, "stock": stock}, headers=headers)
        assert response.status_code == 422
        assert snapshot() == before

        response = client.put(f"/inventory/{item_id}/stock", json={"new_stock": stock}, headers=headers)
        assert response.status_code == 422
        assert snapshot() == before

    for amount, movement_type in ((-1, "IN"), (0, "IN"), (1.5, "OUT"), (1.0, "OUT"), (True, "OUT"), ("1", "OUT"), (1, "TRANSFER")):
        before = snapshot()
        response = client.patch(f"/inventory/{item_id}/stock", json={"amount": amount, "type": movement_type}, headers=headers)
        assert response.status_code == 422
        assert snapshot() == before

    before = snapshot()
    response = client.patch(f"/inventory/{item_id}/stock", json={"amount": 3, "type": "OUT"}, headers=headers)
    assert response.status_code == 400
    assert response.json()["detail"] == "Stok tidak mencukupi untuk pengurangan ini"
    assert snapshot() == before

    response = client.patch(f"/inventory/{item_id}/stock", json={"amount": 2, "type": "OUT"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["new_stock"] == 0
    assert snapshot()[0] == 0

    assert client.put(f"/inventory/{item_id}/stock", json={"new_stock": 0}, headers=headers).status_code == 200
    assert client.put(f"/inventory/{item_id}", json={"name": "Test item", "price": 10, "stock": 0}, headers=headers).status_code == 200
    assert client.patch(f"/inventory/{item_id}/stock", json={"amount": 1, "type": "in"}, headers=headers).json()["new_stock"] == 1
