from typing import List

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session

from app.core import security
from app.db import models
from app.db.session import get_db
from app import schemas
from app.services.inventory_support import clear_inventory_cache, get_owned_item, log_transaction

router = APIRouter(prefix="/inventory", tags=["Stock Management"])

# UPDATE / ADJUST STOCK
# =============================================
@router.put("/{item_id}/stock")
def update_stock(
    item_id: int,
    payload: schemas.StockUpdateRequest,
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, item_id, current_user.id, for_update=True)

    old_stock = db_item.stock
    new_stock = payload.new_stock
    difference = new_stock - old_stock

    if difference == 0:
        return {"message": "Stok tidak mengalami perubahan", "current_stock": db_item.stock}

    db_item.stock = new_stock
    log_transaction(db, db_item, current_user.id, old_stock, "UPDATE",
                    payload.notes or f"Update manual stok dari {old_stock} menjadi {new_stock}")
    db.commit()

    clear_inventory_cache(current_user.id)
    return {
        "message": "Stok berhasil diperbarui",
        "item_id": item_id,
        "old_stock": old_stock,
        "new_stock": new_stock
    }

@router.patch("/{id}/stock")
def adjust_stock(
    id: int,
    payload: schemas.StockAdjustRequest,
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, id, current_user.id, for_update=True)

    old_stock = db_item.stock
    amount = payload.amount
    log_type = payload.type

    if log_type == "IN":
        new_stock = old_stock + amount
    else:
        if old_stock < amount:
            raise HTTPException(status_code=400, detail="Stok tidak mencukupi untuk pengurangan ini")
        new_stock = old_stock - amount

    db_item.stock = new_stock
    log_transaction(db, db_item, current_user.id, old_stock, "UPDATE",
                    payload.notes or f"Penyesuaian stok ({log_type})")
    db.commit()

    clear_inventory_cache(current_user.id)
    return {
        "message": f"Stok berhasil di-adjust ({log_type})",
        "item_id": id,
        "old_stock": old_stock,
        "new_stock": new_stock
    }

@router.get("/{item_id}/legacy-logs", response_model=List[schemas.StockLogResponse])
def get_stock_logs(
    item_id: int,
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    get_owned_item(db, item_id, current_user.id)

    return (db.query(models.StockLog).filter(models.StockLog.item_id == item_id)
            .order_by(models.StockLog.created_at.desc(), models.StockLog.id.desc())
            .offset(skip).limit(limit).all())
