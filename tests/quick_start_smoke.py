"""Run against the disposable Quick Start API only."""
import csv
from io import BytesIO, StringIO
import secrets
import sys
import time
from uuid import uuid4

import httpx
from PIL import Image


def main(url):
    with httpx.Client(base_url=url, timeout=15) as client:
        for _ in range(60):
            try:
                if client.get("/").is_success:
                    break
            except httpx.TransportError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("API belum siap")

        account = {"username": "smoke_" + uuid4().hex, "password": secrets.token_urlsafe(24)}
        assert client.post("/register", json=account).status_code == 201
        login = client.post("/login", data=account)
        login.raise_for_status()
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        item = {"name": "Barang smoke", "stock": 0, "price": 100}
        created = client.post("/inventory/", json=item)
        assert created.status_code == 201
        path = f"/inventory/{created.json()['id']}"
        for kind, amount, balance in [("IN", 7, 7), ("OUT", 2, 5)]:
            mutation = client.patch(path + "/stock", json={"type": kind, "amount": amount})
            mutation.raise_for_status()
            assert mutation.json()["new_stock"] == balance
        history = client.get(path + "/logs").raise_for_status().json()
        assert [(r["transaction_type"], r["stock_before"], r["stock_after"], r["delta"])
                for r in reversed(history)] == [("CREATE", 0, 0, 0), ("IN", 0, 7, 7), ("OUT", 7, 5, -2)]
        report = client.get("/inventory/export/csv").raise_for_status()
        rows = list(csv.DictReader(StringIO(report.text)))
        assert len(rows) == 1 and rows[0]["Nama Barang"] == item["name"] and rows[0]["Sisa Stock"] == "5"
        image = BytesIO()
        Image.new("RGB", (2, 2)).save(image, "PNG")
        uploaded = client.post(path + "/image", files={"file": ("image.png", image.getvalue(), "image/png")})
        image_url = uploaded.raise_for_status().json()["image_url"]
        with Image.open(BytesIO(client.get(image_url).raise_for_status().content)) as decoded:
            assert decoded.size == (2, 2) and decoded.getpixel((0, 0)) == (0, 0, 0)


if __name__ == "__main__":
    main(sys.argv[1])
