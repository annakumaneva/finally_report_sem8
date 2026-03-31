# schemas/recommendation.py
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum

class InteractionType(str, Enum):
    VIEW = "view"
    ADD_TO_CART = "add_to_cart"
    REMOVE_FROM_CART = "remove_from_cart"
    ORDER = "order"
    RATING = "rating"
    CLICK = "click"

class SourceType(str, Enum):
    MOBILE_APP = "mobile_app"
    WEBSITE = "website"
    MOBILE_BROWSER = "mobile_browser"

# ----- User Interaction Schemas -----
class UserInteractionBase(BaseModel):
    user_id: int = Field(..., gt=0)
    dish_id: int = Field(..., gt=0)
    restaurant_id: int = Field(..., gt=0)
    interaction_type: InteractionType
    weight: Optional[int] = Field(1, ge=-10, le=10)
    view_duration_sec: Optional[int] = Field(None, ge=0)
    rating: Optional[int] = Field(None, ge=1, le=5)
    source: SourceType = SourceType.MOBILE_APP
    recommendation_id: Optional[int] = None
    session_id: Optional[str] = None

class UserInteractionCreate(UserInteractionBase):
    pass

class UserInteractionUpdate(BaseModel):
    interaction_type: Optional[InteractionType] = None
    weight: Optional[int] = Field(None, ge=-10, le=10)
    view_duration_sec: Optional[int] = Field(None, ge=0)
    rating: Optional[int] = Field(None, ge=1, le=5)

class UserInteractionResponse(UserInteractionBase):
    id: int
    timestamp: datetime
    
    class Config:
        from_attributes = True

# ----- Dish Popularity Schemas -----
class DishPopularityBase(BaseModel):
    dish_id: int = Field(..., gt=0)
    restaurant_id: int = Field(..., gt=0)

class DishPopularityCreate(DishPopularityBase):
    pass

class DishPopularityResponse(DishPopularityBase):
    id: int
    view_count: int
    cart_count: int
    order_count: int
    cancel_count: int
    rating_count: int
    avg_rating: float
    total_revenue: float
    conversion_rate: float
    last_updated: Optional[datetime]
    created_at: datetime
    
    class Config:
        from_attributes = True

class DishPopularityStats(BaseModel):
    dish_id: int
    restaurant_id: int
    orders: int
    views: int
    conversion: float
    avg_rating: float

# ----- Recommendation Schemas -----
class RecommendationRequest(BaseModel):
    user_id: int = Field(..., gt=0)
    limit: int = Field(10, ge=1, le=50)
    category: Optional[str] = None
    exclude_dishes: Optional[List[int]] = None

class RecommendedDish(BaseModel):
    dish_id: int
    name: Optional[str] = None
    restaurant_id: int
    score: float
    reason: Optional[str] = None

class RecommendationResponse(BaseModel):
    user_id: int
    recommendations: List[RecommendedDish]
    generated_at: datetime
    algorithm: str
    personalized: bool = True

class InteractionFeedback(BaseModel):
    user_id: int = Field(..., gt=0)
    dish_id: int = Field(..., gt=0)
    recommendation_id: Optional[int] = None
    action: InteractionType
    session_id: Optional[str] = None

# ----- Popular Dishes (Fallback) -----
class PopularDishesRequest(BaseModel):
    city: Optional[str] = None
    category: Optional[str] = None
    period: str = "week"  # day, week, month
    limit: int = Field(10, ge=1, le=50)