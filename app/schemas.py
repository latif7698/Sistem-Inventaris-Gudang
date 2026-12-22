from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import List, Literal, Optional
from datetime import datetime

class InventoryBase(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    price: int = Field(..., ge=0)
    stock: int = Field(..., ge=0, strict=True)
    description: Optional[str] = Field(None, max_length=1000)
    image_url: Optional[str] = None

class InventoryCreate(InventoryBase):
    pass

class InventorySchema(InventoryBase):
    id: int = Field(..., ge=1)
    owner_id: Optional[int] = None
    is_deleted: Optional[bool] = False
    model_config = ConfigDict(from_attributes=True)

# ---- USER -----
class UserSchema(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=100)
    model_config = ConfigDict(from_attributes=True)

# ---- LOGIN ----
class LoginSchema(BaseModel):
    username: str
    password: str
    model_config = ConfigDict(from_attributes=True)

# ---- Untuk Mengirim Data Riwayat ----
class StockLogResponse(BaseModel):
    id: int
    item_id: int
    change_amount: int | None
    log_type: str | None
    user_id: Optional[int] = None
    created_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)

class StockUpdateRequest(BaseModel):
    new_stock: int = Field(..., ge=0, strict=True)
    notes: Optional[str] = None

class StockAdjustRequest(BaseModel):
    amount: int = Field(..., gt=0, strict=True)
    type: Literal["IN", "OUT"] = "IN"
    notes: Optional[str] = None

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, value):
        return value.upper() if isinstance(value, str) else value

"""Schemas untuk Transaksi"""
class TransactionBase(BaseModel):
    item_id: int
    transaction_type: str
    quantity: int
    notes: Optional[str] = None

class TransactionCreate(TransactionBase):
    pass 

class TransactionResponse(TransactionBase):
    id: int
    transaction_type: str | None
    quantity: int | None
    stock_before: int | None
    stock_after: int | None
    delta: int | None
    user_id: int | None
    timestamp: datetime | None
    model_config = ConfigDict(from_attributes=True)
