from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from database.connection import Base
from typing import Optional
from enum import Enum as PyEnum

class DeliveryStatus(str, PyEnum):
    PENDING = "pending"
    COURIER_ASSIGNED = "courier_assigned"
    PICKED_UP = "picked_up"
    IN_DELIVERY = "in_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

class Courier(Base):
    __tablename__ = "couriers"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    phone = Column(String)
    is_active = Column(String, default=True)
    rating = Column(Float, default=0.0)

class Delivery(Base):
    __tablename__ = "deliveries"
    
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True)
    courier_id = Column(Integer, ForeignKey("couriers.id"))
    status = Column(String, default=DeliveryStatus.PENDING.value)
    delivery_address = Column(String)
    estimated_time = Column(Integer)  # минуты
    tracking_url = Column(String)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
