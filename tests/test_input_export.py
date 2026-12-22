import csv
import io

from app.api import inventory
from app.db.models import InventoryDB
from tests.test_owner_privacy import account


def test_inventory_input_and_list_contract(client, monkeypatch):
    monkeypatch.setattr(inventory.send_notification_email, "delay", lambda *_: None)
    headers = account(client, "list_owner")
    schema = client.get("/openapi.json").json()["components"]["schemas"]["InventoryCreate"]
    assert "id" not in schema["properties"]
    ids = []
    for name in ("Alpha", "Bravo"):
        response = client.post("/inventory/", headers=headers, json={
            "id": 9051, "name": name, "price": 1, "stock": 2,
        })
        assert response.status_code == 201
        ids.append(response.json()["id"])
    assert len(set(ids)) == 2 and 9051 not in ids

    response = client.get("/inventory/", headers=headers, params={
        "sort_by": "name", "order": "DESC", "skip": 1, "limit": 1,
    })
    assert [item["name"] for item in response.json()] == ["Alpha"]
    for path in ("/inventory/", "/transactions/", f"/transactions/item/{ids[0]}",
                 f"/inventory/{ids[0]}/logs", f"/inventory/{ids[0]}/legacy-logs"):
        for key, value in (("limit", 0), ("limit", 101), ("skip", -1), ("skip", "bad")):
            error = client.get(path, headers=headers, params={key: value})
            assert error.status_code == 422
            assert error.json()["detail"][0]["loc"] == ["query", key]
        assert client.get(path, headers=headers, params={"limit": 100, "skip": 0}).is_success
    for key, value in (("sort_by", "owner"), ("order", "reverse")):
        error = client.get("/inventory/", headers=headers, params={key: value})
        assert error.status_code == 422
        assert error.json()["detail"][0]["loc"] == ["query", key]


def test_csv_text_roundtrip_and_owner_isolation(client, db, monkeypatch):
    monkeypatch.setattr(inventory.send_notification_email, "delay", lambda *_: None)
    owner = account(client, "export_owner")
    other = account(client, "other_owner")
    def create(headers, name, description):
        response = client.post("/inventory/", headers=headers, json={
            "name": name, "price": 7, "stock": 3, "description": description,
        })
        assert response.status_code == 201
        return response.json()["id"]

    plain = 'Barang, "A"\nbaris berikut'
    expected = {}
    for value in ("=1+1", "+12", "-42", "@abc", "\tdata", "\rdata", "\ndata", "  =1"):
        item_id = create(owner, value, value)
        expected[str(item_id)] = ["'" + value, "7", "3", "'" + value, "Tidak Ada Gambar"]
    item_id = create(owner, plain, plain)
    db.get(InventoryDB, item_id).image_url = "=1+2"
    db.commit()
    expected[str(item_id)] = [plain, "7", "3", plain, "'=1+2"]
    create(other, "Barang pribadi", plain)
    deleted = create(owner, "Barang nonaktif", plain)
    assert client.delete(f"/inventory/{deleted}", headers=owner).is_success
    response = client.get("/inventory/export/csv", headers=owner)
    assert response.is_success
    reader = csv.reader(io.StringIO(response.text, newline=""))
    assert next(reader) == ["ID Barang", "Nama Barang", "Harga", "Sisa Stock", "Deskripsi", "Link Gambar"]
    assert {row[0]: row[1:] for row in reader} == expected
