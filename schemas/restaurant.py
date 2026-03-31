from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List
from .menu_item import MenuItemResponse  # если есть схема для MenuItem

class RestaurantCreate(BaseModel):
    name: str = Field(..., min_length=1, description="Название ресторана")
    address: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=20)
    email: Optional[str] = Field(None)
    rating: float = Field(0.0, ge=0.0, le=5.0)
    delivery_time: Optional[int] = Field(None, ge=0)
    delivery_fee: float = Field(0.0, ge=0.0)
    is_active: bool = Field(True)

class RestaurantResponse(RestaurantCreate):
    id: int
    created_at: datetime
    
    class Config:
        from_attributes = True  # для совместимости с SQLAlchemy >=2.0
