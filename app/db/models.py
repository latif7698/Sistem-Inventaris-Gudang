from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Enum, Boolean, CheckConstraint
from app.db.session import Base
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum

class InventoryDB(Base):
    __tablename__ = "inventory" 
    __table_args__ = (CheckConstraint("stock >= 0", name="ck_inventory_stock_nonnegative"),)

    id = Column(Integer, primary_key = True, index=True) 
    name = Column(String(100), index = True, nullable= False )
    price = Column(Integer, nullable= False)
    stock = Column(Integer, nullable= False)
    description = Column(String(1000), nullable = True)
    owner_id = Column(Integer, ForeignKey("users.id"))
    image_url = Column(String, nullable = True) 
    is_deleted = Column(Boolean, default=False) 
    owner = relationship("UserDB", back_populates = "items")
    logs = relationship("StockLog", back_populates="item", cascade="all, delete")


class LogType(enum.Enum):
    IN = "IN"
    OUT = "OUT"
    UPDATE = "UPDATE"

class StockLog(Base):
    __tablename__ = "stock_logs"
    __table_args__ = (CheckConstraint(
        "log_type IS NULL OR log_type NOT IN ('IN', 'OUT') "
        "OR (change_amount IS NOT NULL AND change_amount > 0)",
        name="ck_stock_logs_physical_amount_positive",
    ),)

    id = Column(Integer, primary_key = True, index = True)
    item_id = Column(Integer, ForeignKey("inventory.id", ondelete="CASCADE"))
    change_amount = Column(Integer) 
    log_type = Column(Enum(LogType)) 
    user_id = Column(Integer, ForeignKey("users.id",ondelete="SET NULL"),nullable = True) 
    user_actor = relationship("UserDB")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    item = relationship("InventoryDB", back_populates = "logs")


class UserDB(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key = True, index = True)
    username = Column(String(50), unique=True, index = True) 
    hashed_password = Column(String(255)) 

    items = relationship("InventoryDB", back_populates = "owner")

class TransactionDB(Base):
    __tablename__ = "transactions"

    __table_args__ = (
        CheckConstraint("transaction_type IN ('IN','OUT','CREATE','UPDATE','SOFT_DELETE','RESTORE')",
                        name="ck_transactions_valid_type"),
        CheckConstraint("quantity > 0", name="ck_transactions_positive_quantity"),
    )

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, ForeignKey("inventory.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    transaction_type = Column(String, nullable=False)
    stock_before = Column(Integer)
    stock_after = Column(Integer)
    delta = Column(Integer)
    quantity = Column(Integer, nullable=False)
    notes = Column(String, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
