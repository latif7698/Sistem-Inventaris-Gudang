import csv
import io
import logging
import re

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import BigInteger, case, cast, func
from sqlalchemy.orm import Session

from app.core import security
from app.db import models
from app.db.session import get_db
from app.services.inventory_support import redis_client

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/inventory", tags=["Inventory Reports"])

def csv_text(value: str | None) -> str:
    if value and re.match(r"^[\s\ufeff]*[=+@＝＋－＠\x00-\x1f-]", value):
        return "'" + value
    return value or ""


# EXPORT TO CSV (LAPORAN MANAJER)
# =======================================
@router.get("/export/csv")
def export_inventory_csv(
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user) 
):
    """Download seluruh data inventaris saat ini dalam format CSV (Excel)"""
    items = db.query(models.InventoryDB).filter(
        models.InventoryDB.owner_id == current_user.id,
        models.InventoryDB.is_deleted == False,
    ).all()
    stream = io.StringIO(newline="")
    writer = csv.writer(stream) 
    writer.writerow(["ID Barang", "Nama Barang", "Harga", "Sisa Stock", "Deskripsi", "Link Gambar"])
    for item in items:
        writer.writerow([
            item.id,
            csv_text(item.name),
            item.price,
            item.stock,
            csv_text(item.description),
            csv_text(item.image_url or "Tidak Ada Gambar")
        ])
    stream.seek(0)
    response = StreamingResponse(iter([stream.getvalue()]), media_type="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=Laporan_Stock_Gudang.csv"
    return response

# ========================================
# DASHBOARD STATISTICS (AGREGASI)
# ========================================
@router.get("/dashboard/stats")
def get_dashboard_statistics(
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user) 
):
    """Menampilkan ringkasan data inventaris (Total barang, total nilai aset, dan barang dengan stok menipis)"""
    total_items = db.query(models.InventoryDB).filter(
        models.InventoryDB.owner_id == current_user.id,
        models.InventoryDB.is_deleted == False,
    ).count()

    total_asset_value = db.query(
        func.sum(models.InventoryDB.price * cast(models.InventoryDB.stock, BigInteger))
    ).filter(
        models.InventoryDB.owner_id == current_user.id,
        models.InventoryDB.is_deleted == False,
    ).scalar() or 0

    low_stock_items = db.query(models.InventoryDB).filter(
        models.InventoryDB.is_deleted == False,
        models.InventoryDB.owner_id == current_user.id,
        models.InventoryDB.stock <= 5 
    ).all()

    delta = models.TransactionDB.delta
    total_in, total_out = db.query(
        func.sum(case((delta > 0, delta), else_=0)),
        func.sum(case((delta < 0, -delta), else_=0)),
    ).join(models.InventoryDB, models.TransactionDB.item_id == models.InventoryDB.id).filter(
        models.InventoryDB.owner_id == current_user.id,
    ).one()

    return {
        "summary": {
            "total_in": total_in or 0,
            "total_out": total_out or 0,
            "total_active_items": total_items,
            "total_asset_value_idr": total_asset_value,
            "low_stock_alert_count": len(low_stock_items)
        },
        "low_stock_items": low_stock_items
    }

# ====================================================
# TRENDING KEYWORD SEARCH (FITUR UNGGULAN REDIS)
# ====================================================
@router.get("/trending")
def get_trending_searches(
    current_user: models.UserDB = Depends(security.get_current_user),
):
    """Mengambil 5 kata kunci pencarian paling populer dari Redis"""
    if not redis_client:
        return []
    try:
        trending_data = redis_client.zrevrange(f"trending_search:{current_user.id}", 0, 4, withscores=True)
        results = []
        for keyword, score in trending_data:
            results.append({
                "keyword": keyword,
                "search_count": int(score) 
            })
        return results
    except Exception as e:
        logger.debug(f"Redis trending search bypassed: {e}")
        return []

