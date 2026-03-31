# models/intelligence_models.py
from sqlalchemy import Column, Integer, String, Float, DateTime, JSON, ForeignKey, Date, Index
from sqlalchemy.sql import func
from database.connection import Base

class UserSimilarity(Base):
    """Модель для хранения похожести между пользователями"""
    __tablename__ = "user_similarity"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id_1 = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    user_id_2 = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    similarity_score = Column(Float, nullable=False)  # от 0 до 1
    based_on = Column(String, default="combined")  # orders, views, combined
    common_items = Column(Integer, default=0)  # количество общих блюд
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())
    
    # Составной индекс для быстрого поиска
    __table_args__ = (
        Index('idx_user_similarity_pair', 'user_id_1', 'user_id_2', unique=True),
    )


class ItemSimilarity(Base):
    """Модель для хранения похожести между блюдами"""
    __tablename__ = "item_similarity"
    
    id = Column(Integer, primary_key=True, index=True)
    dish_id_1 = Column(Integer, nullable=False, index=True)
    dish_id_2 = Column(Integer, nullable=False, index=True)
    similarity_score = Column(Float, nullable=False)  # от 0 до 1
    co_occurrence_count = Column(Integer, default=0)  # сколько раз встречались вместе
    based_on = Column(String, default="co_occurrence")  # co_occurrence, rating, both
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index('idx_item_similarity_pair', 'dish_id_1', 'dish_id_2', unique=True),
    )


class RecommendationAnalytics(Base):
    """Модель для аналитики эффективности рекомендаций"""
    __tablename__ = "recommendation_analytics"
    
    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False, index=True)
    algorithm = Column(String, nullable=False)  # popular_based, collaborative, hybrid
    
    # Показы и клики
    impressions = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    ctr = Column(Float, default=0.0)  # click-through rate
    
    # Конверсия
    orders_from_recommendations = Column(Integer, default=0)
    conversion_rate = Column(Float, default=0.0)
    
    # Финансовые метрики
    revenue_from_recommendations = Column(Float, default=0.0)
    avg_order_value = Column(Float, default=0.0)
    
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())


class UserSegment(Base):
    """Модель для сегментации пользователей"""
    __tablename__ = "user_segments"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    segment_name = Column(String, nullable=False)  # active, gourmet, budget, new, churned
    segment_score = Column(Float, default=1.0)  # уверенность в классификации
    criteria = Column(JSON)  # какие критерии использовались
    valid_from = Column(DateTime(timezone=True), server_default=func.now())
    valid_to = Column(DateTime(timezone=True), nullable=True)  # null = текущий сегмент


class DemandForecast(Base):
    """Модель для прогнозирования спроса"""
    __tablename__ = "demand_forecast"
    
    id = Column(Integer, primary_key=True, index=True)
    dish_id = Column(Integer, nullable=False, index=True)
    restaurant_id = Column(Integer, nullable=False, index=True)
    forecast_date = Column(Date, nullable=False)
    forecast_hour = Column(Integer, nullable=False)  # 0-23
    
    predicted_orders = Column(Float, nullable=False)  # прогнозируемое количество
    confidence_lower = Column(Float)  # нижняя граница
    confidence_upper = Column(Float)  # верхняя граница
    
    model_version = Column(String, default="v1.0")
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
    
    __table_args__ = (
        Index('idx_forecast_dish_hour', 'dish_id', 'forecast_date', 'forecast_hour'),
    )