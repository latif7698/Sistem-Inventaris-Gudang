from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas
from app.core import security
from app.db import models
from app.db.session import get_db
from app.services.inventory_support import get_owned_item

inventory_history_router = APIRouter(prefix="/inventory", tags=["Transactions"])
router = APIRouter(prefix="/transactions", tags=["Transactions"])


@router.get("/", response_model=List[schemas.TransactionResponse])
def get_all_transactions(
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user),
):
    return (
        db.query(models.TransactionDB)
        .join(models.InventoryDB, models.TransactionDB.item_id == models.InventoryDB.id)
        .filter(models.InventoryDB.owner_id == current_user.id)
        .order_by(models.TransactionDB.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@inventory_history_router.get("/{item_id}/logs", response_model=List[schemas.TransactionResponse])
@router.get("/item/{item_id}", response_model=List[schemas.TransactionResponse])
def get_item_transactions(
    item_id: int,
    limit: int = Query(50, ge=1, le=100),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user),
):
    get_owned_item(db, item_id, current_user.id)
    return (
        db.query(models.TransactionDB)
        .filter(models.TransactionDB.item_id == item_id)
        .order_by(models.TransactionDB.id.desc())
        .offset(skip).limit(limit)
        .all()
    )
