# models/recommendation.py
from sqlalchemy import Column, Integer, String, Float, DateTime, Enum, Text, JSON, ForeignKey, Boolean
from sqlalchemy.sql import func
from database.connection import Base
import enum

from models.intelligence_models import (
    UserSimilarity, 
    ItemSimilarity, 
    RecommendationAnalytics, 
    UserSegment,
    DemandForecast
)

class InteractionType(str, enum.Enum):
    VIEW = "view"
    ADD_TO_CART = "add_to_cart"
    REMOVE_FROM_CART = "remove_from_cart"
    ORDER = "order"
    RATING = "rating"
    CLICK = "click"

class SourceType(str, enum.Enum):
    MOBILE_APP = "mobile_app"
    WEBSITE = "website"
    MOBILE_BROWSER = "mobile_browser"

class UserInteraction(Base):
    __tablename__ = "user_interactions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    dish_id = Column(Integer, nullable=False, index=True)
    restaurant_id = Column(Integer, nullable=False, index=True)
    interaction_type = Column(Enum(InteractionType), nullable=False)
    weight = Column(Integer, default=1)
    view_duration_sec = Column(Integer, nullable=True)
    rating = Column(Integer, nullable=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    source = Column(Enum(SourceType), default=SourceType.MOBILE_APP)
    
    # Дополнительные поля для отслеживания эффективности
    recommendation_id = Column(Integer, nullable=True)  # ID рекомендации, если пришло из рекомендаций
    session_id = Column(String, nullable=True)  # ID сессии для группировки

class DishPopularity(Base):
    __tablename__ = "dish_popularity"
    
    id = Column(Integer, primary_key=True, index=True)
    dish_id = Column(Integer, unique=True, nullable=False, index=True)
    restaurant_id = Column(Integer, nullable=False, index=True)
    
    # Статистика
    view_count = Column(Integer, default=0)
    cart_count = Column(Integer, default=0)
    order_count = Column(Integer, default=0)
    cancel_count = Column(Integer, default=0)
    rating_count = Column(Integer, default=0)
    avg_rating = Column(Float, default=0.0)
    total_revenue = Column(Float, default=0.0)
    
    # Коэффициенты
    conversion_rate = Column(Float, default=0.0)  # заказы/просмотры
    
    # Временные метки
    last_updated = Column(DateTime(timezone=True), onupdate=func.now())
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class RecommendationCache(Base):
    __tablename__ = "recommendation_cache"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    recommended_dishes = Column(JSON)  # Список ID блюд
    algorithm = Column(String, default="collaborative_filtering")
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True))
    times_shown = Column(Integer, default=0)
    times_clicked = Column(Integer, default=0)