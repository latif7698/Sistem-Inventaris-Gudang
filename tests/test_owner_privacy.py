import io

from PIL import Image

from app.api import inventory, reports
from app.services import inventory_support


def account(client, name):
    assert client.post("/register", json={"username": name, "password": "test-password"}).status_code == 201
    response = client.post("/login", data={"username": name, "password": "test-password"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_item(client, headers, name, price=100, stock=2):
    response = client.post(
        "/inventory/",
        json={"name": name, "price": price, "stock": stock},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


def assert_missing(response):
    assert response.status_code == 404
    assert response.json() == {"detail": "Barang tidak ditemukan"}


def test_two_accounts_cannot_read_count_export_or_change_each_others_items(client):
    alice = account(client, "owner_alice")
    bob = account(client, "owner_bob")
    alice_id = create_item(client, alice, "Alice private stock", price=120, stock=2)
    bob_id = create_item(client, bob, "Bob private stock", price=30, stock=8)

    assert [item["id"] for item in client.get("/inventory/", headers=bob).json()] == [bob_id]
    assert client.get("/inventory/", params={"search": "Alice"}, headers=bob).json() == []
    assert [item["id"] for item in client.get("/inventory/", params={"include_deleted": True}, headers=bob).json()] == [bob_id]
    assert_missing(client.get(f"/inventory/{alice_id}", headers=bob))
    assert client.get(f"/inventory/{bob_id}", headers=bob).json()["name"] == "Bob private stock"

    stats = client.get("/inventory/dashboard/stats", headers=bob).json()
    assert stats["summary"] == {
        "total_in": 8,
        "total_out": 0,
        "total_active_items": 1,
        "total_asset_value_idr": 240,
        "low_stock_alert_count": 0,
    }
    assert stats["low_stock_items"] == []
    csv_body = client.get("/inventory/export/csv", headers=bob).text
    assert "Bob private stock" in csv_body
    assert "Alice private stock" not in csv_body

    transactions = client.get("/transactions/", headers=bob).json()
    assert transactions and {row["item_id"] for row in transactions} == {bob_id}
    assert_missing(client.get(f"/transactions/item/{alice_id}", headers=bob))
    assert_missing(client.get(f"/inventory/{alice_id}/logs", headers=bob))
    assert_missing(client.put(f"/inventory/{alice_id}", json={"name": "Stolen", "price": 1, "stock": 1}, headers=bob))
    assert_missing(client.put(f"/inventory/{alice_id}/stock", json={"new_stock": 99}, headers=bob))
    assert_missing(client.patch(f"/inventory/{alice_id}/stock", json={"amount": 1, "type": "OUT"}, headers=bob))
    assert_missing(client.delete(f"/inventory/{alice_id}", headers=bob))
    assert_missing(client.put(f"/inventory/{alice_id}/restore", headers=bob))
    assert_missing(client.post(
        f"/inventory/{alice_id}/image",
        files={"file": ("photo.png", io.BytesIO(b"image"), "image/png")},
        headers=bob,
    ))

    assert client.get(f"/inventory/{alice_id}", headers=alice).json()["stock"] == 2
    assert client.get(f"/transactions/item/{alice_id}", headers=alice).status_code == 200
    assert client.put(f"/inventory/{alice_id}/stock", json={"new_stock": 3}, headers=alice).status_code == 200
    assert client.get(f"/inventory/{alice_id}/logs", headers=alice).status_code == 200
    assert client.patch(f"/inventory/{alice_id}/stock", json={"amount": 1, "type": "IN"}, headers=alice).status_code == 200
    assert client.put(f"/inventory/{alice_id}", json={"name": "Alice updated stock", "price": 120, "stock": 4}, headers=alice).status_code == 200
    assert client.delete(f"/inventory/{alice_id}", headers=alice).status_code == 200
    assert_missing(client.get(f"/inventory/{alice_id}", headers=alice))
    assert client.get(f"/inventory/{alice_id}", params={"include_deleted": True}, headers=alice).status_code == 200
    assert_missing(client.put(f"/inventory/{alice_id}/restore", headers=bob))
    assert client.put(f"/inventory/{alice_id}/restore", headers=alice).status_code == 200


def test_uploaded_image_requires_its_owner(client, monkeypatch, tmp_path):
    (tmp_path / "static" / "images").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    alice = account(client, "image_alice")
    bob = account(client, "image_bob")
    item_id = create_item(client, alice, "Image private stock")
    picture = io.BytesIO()
    Image.new("RGB", (3, 2)).save(picture, "PNG")
    response = client.post(
        f"/inventory/{item_id}/image",
        files={"file": ("photo.png", picture.getvalue(), "image/png")},
        headers=alice,
    )
    assert response.status_code == 200
    image_url = response.json()["image_url"]
    with Image.open(io.BytesIO(client.get(image_url, headers=alice).content)) as decoded:
        assert decoded.size == (3, 2) and decoded.getpixel((0, 0)) == (0, 0, 0)
    assert_missing(client.get(image_url, headers=bob))
    assert client.get(image_url).status_code == 401


class MemoryRedis:
    def __init__(self):
        self.values = {}
        self.scores = {}

    def get(self, key):
        return self.values.get(key)

    def setex(self, key, seconds, value):
        self.values[key] = value

    def scan_iter(self, pattern):
        prefix = pattern.removesuffix("*")
        return (key for key in list(self.values) if key.startswith(prefix))

    def delete(self, key):
        self.values.pop(key, None)

    def zincrby(self, key, amount, member):
        scores = self.scores.setdefault(key, {})
        scores[member] = scores.get(member, 0) + amount

    def zrevrange(self, key, start, stop, withscores=False):
        values = sorted(self.scores.get(key, {}).items(), key=lambda entry: entry[1], reverse=True)
        return values[start:stop + 1]


def test_cache_and_trending_are_scoped_and_only_owner_cache_is_invalidated(client, monkeypatch):
    cache = MemoryRedis()
    monkeypatch.setattr(inventory, "redis_client", cache)
    monkeypatch.setattr(inventory_support, "redis_client", cache)
    monkeypatch.setattr(reports, "redis_client", cache)
    alice = account(client, "cache_alice")
    bob = account(client, "cache_bob")
    alice_id = create_item(client, alice, "Alice cache stock")
    bob_id = create_item(client, bob, "Bob cache stock")

    assert [item["id"] for item in client.get("/inventory/", headers=alice).json()] == [alice_id]
    assert [item["id"] for item in client.get("/inventory/", headers=bob).json()] == [bob_id]
    assert [item["id"] for item in client.get("/inventory/", headers=bob).json()] == [bob_id]
    assert len([key for key in cache.values if key.startswith("inventory_search:")]) == 2

    client.get("/inventory/", params={"search": "Alice"}, headers=alice)
    assert client.get("/inventory/trending", headers=alice).json()[0]["keyword"] == "alice"
    assert client.get("/inventory/trending", headers=bob).json() == []
    assert client.get("/inventory/trending").status_code == 401

    assert client.patch(f"/inventory/{alice_id}/stock", json={"amount": 1}, headers=alice).status_code == 200
    assert all(not key.startswith("inventory_search:1:") for key in cache.values)
    assert any(key.startswith("inventory_search:2:") for key in cache.values)
