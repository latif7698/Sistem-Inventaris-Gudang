from app.api import inventory
from app.db import models
from tests.test_owner_privacy import account, create_item


def test_physical_history_and_administrative_actions(client, db, monkeypatch):
    monkeypatch.setattr(inventory.send_notification_email, "delay", lambda *_: None)
    headers = account(client, "history_owner")
    item = create_item(client, headers, "Stock history", stock=4)
    path = f"/inventory/{item}"
    db.add(models.TransactionDB(item_id=item, user_id=db.get(models.InventoryDB, item).owner_id, transaction_type="OUT", quantity=99))
    db.add(models.StockLog(item_id=item, log_type=models.LogType.OUT, change_amount=99))
    db.commit()

    def totals():
        summary = client.get("/inventory/dashboard/stats", headers=headers).json()["summary"]
        return summary["total_in"], summary["total_out"]

    assert totals() == (4, 0)
    assert client.put(path + "/stock", headers=headers, json={"new_stock": 1}).is_success
    assert client.patch(path + "/stock", headers=headers, json={"type": "IN", "amount": 2}).is_success
    assert client.put(path, headers=headers, json={"name": "Renamed", "price": 10, "stock": 2}).is_success
    assert totals() == (6, 4)
    assert client.delete(path, headers=headers).is_success
    assert totals() == (6, 4)
    assert client.put(path + "/restore", headers=headers).is_success
    assert totals() == (6, 4)

    rows = client.get(f"/transactions/item/{item}", headers=headers).json()
    assert client.get(path + "/logs", headers=headers).json() == rows
    assert client.get("/transactions/", headers=headers).json() == rows
    assert [(r["transaction_type"], r["stock_before"], r["stock_after"], r["delta"], r["quantity"])
            for r in reversed(rows)] == [
        ("IN", 0, 4, 4, 4), ("OUT", None, None, None, 99), ("OUT", 4, 1, -3, 3),
        ("IN", 1, 3, 2, 2), ("UPDATE", 3, 3, 0, 1), ("OUT", 3, 2, -1, 1),
        ("SOFT_DELETE", 2, 2, 0, 1), ("RESTORE", 2, 2, 0, 1),
    ]
    archive = client.get(path + "/legacy-logs", headers=headers).json()
    assert [(r["log_type"], r["change_amount"]) for r in archive] == [("OUT", 99)]
