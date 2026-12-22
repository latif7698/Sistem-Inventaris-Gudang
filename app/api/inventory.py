import json
import logging
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, Request, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.core import security
from app.db import models
from app.db.session import get_db
from app import schemas
from app.schemas import InventorySchema
from app.tasks.worker import send_notification_email
from app.services.inventory_support import (
    check_rate_limit, clear_inventory_cache, get_owned_item, log_transaction, redis_client,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/inventory", tags=["Inventory Management"])

# READ ALL & SEARCH INVENTORY (DENGAN CACHING)
# ========================================
@router.get("/", response_model=List[InventorySchema])
def read_all_inventory(
    search: Optional[str] = None,
    min_price: Optional[int] = None, 
    max_price: Optional[int] = None,
    limit: int = Query(10, ge=1, le=100),
    skip: int = Query(0, ge=0),
    sort_by: Literal["id", "name", "price", "stock"] = "id",
    order: str = Query("asc", pattern="^([aA][sS][cC]|[dD][eE][sS][cC])$"),
    include_deleted: bool = False,
    db: Session = Depends(get_db),
    request: Request = None,
    current_user: models.UserDB = Depends(security.get_current_user)
):
    if request:
        check_rate_limit(request)

    cache_key = f"inventory_search:{current_user.id}:{search}:{min_price}:{max_price}:{limit}:{skip}:{sort_by}:{order}:{include_deleted}"

    if redis_client:
        try:
            if search:
                search_term = search.strip().lower()
                redis_client.zincrby(f"trending_search:{current_user.id}", 1, search_term)

            cached_data = redis_client.get(cache_key)
            if cached_data:
                logger.info("Serving data from Redis Cache")
                return json.loads(cached_data)
        except Exception as e:
            logger.debug(f"Redis cache get bypassed: {e}")

    query = db.query(models.InventoryDB).filter(models.InventoryDB.owner_id == current_user.id)

    if not include_deleted:
        query = query.filter(models.InventoryDB.is_deleted == False)

    if search:
        query = query.filter(models.InventoryDB.name.ilike(f"%{search}%"))

    if min_price is not None:
        query = query.filter(models.InventoryDB.price >= min_price)

    if max_price is not None:
        query = query.filter(models.InventoryDB.price <= max_price)

    sort_column = getattr(models.InventoryDB, sort_by)
    if order.lower() == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(asc(sort_column))

    items = query.offset(skip).limit(limit).all()

    if redis_client:
        try:
            items_dict = jsonable_encoder(items)
            redis_client.setex(cache_key, 60, json.dumps(items_dict))
        except Exception as e:
            logger.debug(f"Redis cache set bypassed: {e}")

    return items


@router.get("/{id:int}", response_model=InventorySchema)
def read_item(
    id: int,
    include_deleted: bool = False,
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user),
):
    item = get_owned_item(db, id, current_user.id)
    if item.is_deleted and not include_deleted:
        raise HTTPException(status_code=404, detail="Barang tidak ditemukan")
    return item

# =========================================
# CREATE INVENTORY
# =========================================
@router.post("/", status_code=201)
def create_inventory(
    item: schemas.InventoryCreate, 
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    new_item = models.InventoryDB(
        name=item.name,
        price=item.price,
        stock=item.stock,
        description=item.description,
        owner_id=current_user.id
    )

    db.add(new_item)
    db.flush()
    log_transaction(db, new_item, current_user.id, 0, "CREATE", "Stok awal barang baru dibuat")
    db.commit()
    db.refresh(new_item)

    try:
        send_notification_email.delay(new_item.name)
    except Exception as e:
        logger.warning(f"Celery task send_notification_email skipped: {e}")

    clear_inventory_cache(current_user.id)
    return new_item

# ==========================================
# UPDATE INVENTORY
# ==========================================
@router.put("/{id}", response_model=InventorySchema)
def update_item(
    id: int,
    item_update: schemas.InventoryCreate,
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, id, current_user.id, for_update=True)

    old_stock = db_item.stock
    metadata_changed = (db_item.name, db_item.price, db_item.description) != (
        item_update.name, item_update.price, item_update.description
    )
    db_item.name = item_update.name
    db_item.price = item_update.price
    db_item.description = item_update.description

    if metadata_changed:
        log_transaction(db, db_item, current_user.id, old_stock, "UPDATE", "Metadata barang diperbarui")
    db_item.stock = item_update.stock
    if db_item.stock != old_stock:
        log_transaction(db, db_item, current_user.id, old_stock, "UPDATE", "Stok barang diperbarui")
    db.commit()
    db.refresh(db_item)

    clear_inventory_cache(current_user.id)
    return db_item

# ============================================
# SOFT DELETE INVENTORY
# ============================================
@router.delete("/{id}")
def delete_item(
    id: int, 
    db: Session = Depends(get_db), 
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, id, current_user.id, for_update=True)

    if db_item.is_deleted:
        raise HTTPException(status_code=400, detail="Barang ini sudah dihapus sebelumnya")

    db_item.is_deleted = True
    log_transaction(db, db_item, current_user.id, db_item.stock, "SOFT_DELETE", "Barang dinonaktifkan")
    db.commit()

    clear_inventory_cache(current_user.id)
    return {"message": f"Barang {db_item.name} berhasil dinonaktifkan (Soft Delete)"}

# =============================================
# RESTORE INVENTORY
# =============================================
@router.put("/{id}/restore")
def restore_item(
    id: int, 
    db: Session = Depends(get_db), 
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, id, current_user.id, for_update=True)

    if not db_item.is_deleted:
        raise HTTPException(status_code=400, detail="Barang ini aktif, tidak perlu di-restore")

    db_item.is_deleted = False
    log_transaction(db, db_item, current_user.id, db_item.stock, "RESTORE", "Barang dipulihkan")
    db.commit()

    clear_inventory_cache(current_user.id)
    return {"message": f"Barang {db_item.name} berhasil dipulihkan"}

# =============================================
