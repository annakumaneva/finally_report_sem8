from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from enum import Enum

# Рестораны
class RestaurantCreate(BaseModel):
    name: str = Field(..., min_length=1)
    address: str = Field(..., min_length=5)
    phone: Optional[str] = Field(None)
    rating: Optional[float] = Field(0.0, ge=0.0, le=5.0)
    delivery_time: Optional[int] = Field(30, ge=5)

class RestaurantResponse(BaseModel):
    id: int
    name: str
    address: str
    phone: Optional[str]
    rating: float
    delivery_time: int

# Меню
class MenuItemCreate(BaseModel):
    restaurant_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=1)
    price: float = Field(..., ge=0.0)
    category: str = Field(..., min_length=1)

class MenuItemResponse(BaseModel):
    id: int
    restaurant_id: int
    name: str
    price: float
    category: str

# Заказы - СТАРЫЕ
class OrderStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    READY = "ready"
    IN_DELIVERY = "in_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

class OrderItemCreate(BaseModel):
    menu_item_id: int = Field(..., gt=0)
    quantity: int = Field(..., gt=0)
    price: float = Field(..., ge=0.0)

class OrderCreate(BaseModel):
    restaurant_id: int = Field(..., gt=0)
    items: List[OrderItemCreate] = Field(...)
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=10)
    customer_address: str = Field(..., min_length=5)
    total_amount: float = Field(..., ge=10.0)

class OrderResponse(BaseModel):
    id: int
    status: str
    user_id: Optional[int] = None
    restaurant_id: int
    total_amount: float
    customer_name: str
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None
    created_at: Optional[datetime] = None
    items_count: int = 0

# Заказы - НОВЫЕ ДЛЯ ПУБЛИЧНОГО API (БЕЗ АВТОРИЗАЦИИ)
class OrderCreatePublic(BaseModel):
    restaurant_id: int = Field(..., gt=0)
    items: List[OrderItemCreate] = Field(...)
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=10)
    customer_address: str = Field(..., min_length=5)
    total_amount: float = Field(..., ge=10.0)

class OrderPublicResponse(BaseModel):
    id: int
    status: str
    total_amount: float
    customer_name: str
    message: str

# Купоны
class CouponApplyRequest(BaseModel):
    coupon_code: str = Field(..., min_length=3)

# Рейтинг
class RatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None)
