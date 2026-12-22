import logging

import redis
from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.db import models
from app.core.config import get_redis_url

logger = logging.getLogger(__name__)
REDIS_URL = get_redis_url()

try:
    redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)
except Exception as e:
    logger.warning(f"Failed to initialize Redis client: {e}")
    redis_client = None

def check_rate_limit(request: Request):
    """Membatasi user maksimal 5 request per 60 detik berdasarkan IP Address"""
    if not redis_client:
        return
    try:
        client_ip = request.client.host if request.client else "unknown"
        key = f"rate_limit:{client_ip}"
        request_count = redis_client.get(key)

        if request_count and int(request_count) >= 60:
            logger.warning("Rate limit exceeded for IP: %s", client_ip)
            raise HTTPException(
                status_code=429,
                detail="Terlalu banyak request! Server kelelahan. Silahkan coba lagi dalam 1 menit."
            )
        if not request_count:
            redis_client.setex(key, 60, 1)
        else:
            redis_client.incr(key)
    except HTTPException:
        raise
    except Exception as e:
        logger.debug(f"Redis rate limit check bypassed: {e}")

def clear_inventory_cache(owner_id: int):
    """Menghapus semua cache pencarian inventory agar tidak ada data basi"""
    if not redis_client:
        return
    try:
        for key in redis_client.scan_iter(f"inventory_search:{owner_id}:*"):
            redis_client.delete(key)
        logger.info("Inventory cache cleared for owner %s", owner_id)
    except Exception as e:
        logger.debug(f"Redis cache clear bypassed: {e}")


def get_owned_item(db: Session, item_id: int, owner_id: int, *, for_update: bool = False):
    query = db.query(models.InventoryDB).filter(
        models.InventoryDB.id == item_id,
        models.InventoryDB.owner_id == owner_id,
    )
    if for_update:
        query = query.with_for_update()
    item = query.first()
    if item is None:
        raise HTTPException(status_code=404, detail="Barang tidak ditemukan")
    return item


def log_transaction(db: Session, item: models.InventoryDB, user_id: int, stock_before: int,
                    action: str, notes: str | None = None):
    delta = item.stock - stock_before
    if delta > 0:
        action = "IN"
    elif delta < 0:
        action = "OUT"
    db.add(models.TransactionDB(
        item_id=item.id, user_id=user_id, transaction_type=action, quantity=abs(delta) if delta else 1,
        stock_before=stock_before, stock_after=item.stock, delta=delta, notes=notes,
    ))
