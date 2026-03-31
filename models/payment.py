from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
from sqlalchemy.sql import func
from database.connection import Base
from typing import Optional
from enum import Enum as PyEnum

class PaymentStatus(str, PyEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"

class Payment(Base):
    __tablename__ = "payments"
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True)
    amount = Column(Float, nullable=False)
    payment_method = Column(String)  # Kassa, Stripe, card
    status = Column(String, default=PaymentStatus.PENDING.value)
    transaction_id = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
