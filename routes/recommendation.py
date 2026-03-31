# routes/recommendation.py
from fastapi import APIRouter, Depends, HTTPException, Query, Path, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, and_, case
from typing import List, Optional
from datetime import datetime, timedelta, date
import json

from database.connection import get_session
from models.recommendation import UserInteraction, DishPopularity, RecommendationCache, InteractionType
from models.intelligence_models import (
    UserSimilarity, ItemSimilarity, 
    RecommendationAnalytics, UserSegment,
    DemandForecast
)
from schemas.recommendation import (
    UserInteractionCreate, UserInteractionResponse, UserInteractionUpdate,
    DishPopularityResponse, RecommendationResponse, RecommendedDish,
    InteractionFeedback, PopularDishesRequest
)
from services.recommendation_algorithms import RecommendationAlgorithms

recommendation_router = APIRouter(prefix="/api/recommendations", tags=["Рекомендации"])

# ========== USER INTERACTIONS CRUD ==========

@recommendation_router.post("/interactions", response_model=UserInteractionResponse)
async def create_interaction(
    interaction: UserInteractionCreate,
    session: Session = Depends(get_session)
):
    """Создать новое взаимодействие пользователя с блюдом"""
    db_interaction = UserInteraction(**interaction.model_dump())
    session.add(db_interaction)
    session.commit()
    session.refresh(db_interaction)
    
    # Обновляем популярность блюда
    await update_dish_popularity(db_interaction.dish_id, db_interaction, session)
    
    return db_interaction

@recommendation_router.get("/interactions", response_model=List[UserInteractionResponse])
async def get_interactions(
    user_id: Optional[int] = Query(None, description="Фильтр по пользователю"),
    dish_id: Optional[int] = Query(None, description="Фильтр по блюду"),
    interaction_type: Optional[InteractionType] = Query(None, description="Тип взаимодействия"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    session: Session = Depends(get_session)
):
    """Получить список взаимодействий с фильтрацией"""
    query = session.query(UserInteraction)
    
    if user_id:
        query = query.filter(UserInteraction.user_id == user_id)
    if dish_id:
        query = query.filter(UserInteraction.dish_id == dish_id)
    if interaction_type:
        query = query.filter(UserInteraction.interaction_type == interaction_type)
    
    interactions = query.order_by(desc(UserInteraction.timestamp)).offset(skip).limit(limit).all()
    return interactions

@recommendation_router.get("/interactions/{interaction_id}", response_model=UserInteractionResponse)
async def get_interaction(
    interaction_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """Получить взаимодействие по ID"""
    interaction = session.query(UserInteraction).filter(UserInteraction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")
    return interaction

@recommendation_router.put("/interactions/{interaction_id}", response_model=UserInteractionResponse)
async def update_interaction(
    interaction_update: UserInteractionUpdate,
    interaction_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """Обновить взаимодействие"""
    interaction = session.query(UserInteraction).filter(UserInteraction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")
    
    for key, value in interaction_update.model_dump(exclude_unset=True).items():
        setattr(interaction, key, value)
    
    session.commit()
    session.refresh(interaction)
    return interaction

@recommendation_router.delete("/interactions/{interaction_id}")
async def delete_interaction(
    interaction_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """Удалить взаимодействие"""
    interaction = session.query(UserInteraction).filter(UserInteraction.id == interaction_id).first()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")
    
    session.delete(interaction)
    session.commit()
    return {"message": "Interaction deleted successfully"}

# ========== DISH POPULARITY CRUD ==========

@recommendation_router.get("/popularity", response_model=List[DishPopularityResponse])
async def get_popularity(
    restaurant_id: Optional[int] = Query(None),
    min_orders: int = Query(0, ge=0),
    sort_by: str = Query("order_count", pattern="^(order_count|view_count|avg_rating)$"),
    limit: int = Query(50, ge=1, le=200),
    session: Session = Depends(get_session)
):
    """Получить статистику популярности блюд"""
    query = session.query(DishPopularity)
    
    if restaurant_id:
        query = query.filter(DishPopularity.restaurant_id == restaurant_id)
    
    if min_orders > 0:
        query = query.filter(DishPopularity.order_count >= min_orders)
    
    popularity = query.order_by(desc(getattr(DishPopularity, sort_by))).limit(limit).all()
    return popularity

@recommendation_router.get("/popularity/{dish_id}", response_model=DishPopularityResponse)
async def get_dish_popularity(
    dish_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """Получить популярность конкретного блюда"""
    popularity = session.query(DishPopularity).filter(DishPopularity.dish_id == dish_id).first()
    if not popularity:
        raise HTTPException(status_code=404, detail="Dish popularity not found")
    return popularity

@recommendation_router.post("/popularity/update/{dish_id}")
async def refresh_dish_popularity(
    dish_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """Принудительно обновить популярность блюда"""
    await update_dish_popularity(dish_id, None, session, force=True)
    return {"message": f"Popularity for dish {dish_id} updated successfully"}

# ========== RECOMMENDATION ENDPOINTS ==========

@recommendation_router.get("/user/{user_id}", response_model=RecommendationResponse)
async def get_recommendations(
    user_id: int = Path(..., gt=0),
    limit: int = Query(10, ge=1, le=50),
    category: Optional[str] = Query(None),
    session: Session = Depends(get_session)
):
    """Получить персонализированные рекомендации для пользователя"""
    
    # Проверяем кэш
    cache = session.query(RecommendationCache).filter(
        RecommendationCache.user_id == user_id,
        RecommendationCache.expires_at > datetime.now()
    ).first()
    
    if cache:
        # Обновляем статистику показов
        cache.times_shown += 1
        session.commit()
        
        return RecommendationResponse(
            user_id=user_id,
            recommendations=[RecommendedDish(**dish) for dish in cache.recommended_dishes],
            generated_at=cache.generated_at,
            algorithm=cache.algorithm,
            personalized=True
        )
    
    # Получаем историю пользователя
    user_interactions = session.query(UserInteraction).filter(
        UserInteraction.user_id == user_id
    ).order_by(desc(UserInteraction.timestamp)).limit(100).all()
    
    # Если у пользователя мало данных - возвращаем популярные
    if len(user_interactions) < 5:
        return await get_popular_fallback(user_id, limit, category, session)
    
    # Простой алгоритм: рекомендуем популярные блюда из тех же категорий
    liked_dishes = [i.dish_id for i in user_interactions if i.interaction_type in [InteractionType.ORDER, InteractionType.ADD_TO_CART]]
    
    if not liked_dishes:
        return await get_popular_fallback(user_id, limit, category, session)
    
    # Получаем популярные блюда из тех же ресторанов/категорий
    popular = session.query(DishPopularity).filter(
        DishPopularity.order_count > 0,
        ~DishPopularity.dish_id.in_(liked_dishes)
    ).order_by(desc(DishPopularity.order_count)).limit(limit).all()
    
    recommendations = [
        RecommendedDish(
            dish_id=p.dish_id,
            restaurant_id=p.restaurant_id,
            score=p.order_count / (p.view_count + 1),
            reason="Популярное блюдо"
        ) for p in popular
    ]
    
    # Сохраняем в кэш
    cache_entry = RecommendationCache(
        user_id=user_id,
        recommended_dishes=[r.model_dump() for r in recommendations],
        algorithm="popular_based",
        generated_at=datetime.now(),
        expires_at=datetime.now() + timedelta(hours=2)
    )
    session.add(cache_entry)
    session.commit()
    
    return RecommendationResponse(
        user_id=user_id,
        recommendations=recommendations,
        generated_at=datetime.now(),
        algorithm="popular_based",
        personalized=True
    )

@recommendation_router.post("/feedback")
async def track_recommendation_feedback(
    feedback: InteractionFeedback,
    session: Session = Depends(get_session)
):
    """Отследить клик по рекомендации"""
    
    # Создаем взаимодействие
    interaction = UserInteraction(
        user_id=feedback.user_id,
        dish_id=feedback.dish_id,
        restaurant_id=0,  # нужно будет получить
        interaction_type=feedback.action,
        weight=2 if feedback.action == InteractionType.CLICK else 1,
        recommendation_id=feedback.recommendation_id,
        session_id=feedback.session_id
    )
    session.add(interaction)
    
    # Обновляем статистику кликов в кэше
    if feedback.recommendation_id:
        cache = session.query(RecommendationCache).filter(
            RecommendationCache.id == feedback.recommendation_id
        ).first()
        if cache:
            cache.times_clicked += 1
    
    session.commit()
    return {"message": "Feedback recorded"}

@recommendation_router.get("/popular", response_model=List[RecommendedDish])
async def get_popular_dishes(
    city: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    period: str = Query("week"),
    limit: int = Query(10, ge=1, le=50),
    session: Session = Depends(get_session)
):
    """Получить популярные блюда (fallback для новых пользователей)"""
    
    query = session.query(DishPopularity).filter(DishPopularity.order_count > 0)
    
    # Здесь можно добавить фильтрацию по городу через join с ресторанами
    # пока просто возвращаем топ по заказам
    
    popular = query.order_by(desc(DishPopularity.order_count)).limit(limit).all()
    
    return [
        RecommendedDish(
            dish_id=p.dish_id,
            restaurant_id=p.restaurant_id,
            score=p.order_count,
            reason="Популярное блюдо"
        ) for p in popular
    ]

# ========== НОВЫЕ ЭНДПОИНТЫ ДЛЯ ФУНКЦИЙ ИНТЕЛЛЕКТУАЛИЗАЦИИ ==========

# 1. ЭНДПОИНТЫ ДЛЯ РАСЧЕТА ПОХОЖЕСТИ

@recommendation_router.post("/intelligence/calculate-user-similarity")
async def calculate_user_similarity(
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session)
):
    """
    Запускает расчет похожести между пользователями
    Результат сохраняется в таблицу user_similarity
    """
    def task():
        algo = RecommendationAlgorithms(session)
        count = algo.compute_user_similarity()
        print(f"Расчет похожести пользователей завершен: {count} записей")
    
    background_tasks.add_task(task)
    
    return {
        "message": "Расчет похожести пользователей запущен в фоне",
        "status": "processing",
        "estimated_time": "несколько минут"
    }


@recommendation_router.post("/intelligence/calculate-item-similarity")
async def calculate_item_similarity(
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session)
):
    """
    Запускает расчет похожести между блюдами
    Результат сохраняется в таблицу item_similarity
    """
    def task():
        algo = RecommendationAlgorithms(session)
        count = algo.compute_item_similarity()
        print(f"Расчет похожести блюд завершен: {count} записей")
    
    background_tasks.add_task(task)
    
    return {
        "message": "Расчет похожести блюд запущен в фоне",
        "status": "processing"
    }


@recommendation_router.get("/intelligence/similar-users/{user_id}")
async def get_similar_users(
    user_id: int = Path(..., gt=0),
    limit: int = Query(10, ge=1, le=50),
    session: Session = Depends(get_session)
):
    """
    Возвращает пользователей, похожих на указанного
    """
    similar = session.query(UserSimilarity).filter(
        (UserSimilarity.user_id_1 == user_id) | (UserSimilarity.user_id_2 == user_id)
    ).order_by(
        desc(UserSimilarity.similarity_score)
    ).limit(limit).all()
    
    result = []
    for sim in similar:
        other_id = sim.user_id_2 if sim.user_id_1 == user_id else sim.user_id_1
        result.append({
            "user_id": other_id,
            "similarity_score": sim.similarity_score,
            "common_items": sim.common_items,
            "based_on": sim.based_on,
            "calculated_at": sim.calculated_at
        })
    
    return {
        "user_id": user_id,
        "similar_users": result,
        "count": len(result)
    }


@recommendation_router.get("/intelligence/similar-dishes/{dish_id}")
async def get_similar_dishes_intelligence(
    dish_id: int = Path(..., gt=0),
    limit: int = Query(10, ge=1, le=20),
    session: Session = Depends(get_session)
):
    """
    Возвращает блюда, похожие на указанное (на основе коллаборативной фильтрации)
    """
    similar = session.query(ItemSimilarity).filter(
        (ItemSimilarity.dish_id_1 == dish_id) | (ItemSimilarity.dish_id_2 == dish_id)
    ).order_by(
        desc(ItemSimilarity.similarity_score)
    ).limit(limit).all()
    
    result = []
    for sim in similar:
        other_id = sim.dish_id_2 if sim.dish_id_1 == dish_id else sim.dish_id_1
        result.append({
            "dish_id": other_id,
            "similarity_score": sim.similarity_score,
            "co_occurrence": sim.co_occurrence_count,
            "based_on": sim.based_on
        })
    
    return {
        "dish_id": dish_id,
        "similar_dishes": result,
        "count": len(result)
    }


# 2. ЭНДПОИНТЫ ДЛЯ СЕГМЕНТАЦИИ

@recommendation_router.post("/intelligence/segment-users")
async def segment_users(
    background_tasks: BackgroundTasks,
    session: Session = Depends(get_session)
):
    """
    Запускает сегментацию пользователей по поведенческим паттернам
    """
    def task():
        algo = RecommendationAlgorithms(session)
        count = algo.segment_users()
        print(f"Сегментация завершена: {count} пользователей")
    
    background_tasks.add_task(task)
    
    return {
        "message": "Сегментация пользователей запущена в фоне",
        "status": "processing"
    }


@recommendation_router.get("/intelligence/user-segment/{user_id}")
async def get_user_segment_info(
    user_id: int = Path(..., gt=0),
    session: Session = Depends(get_session)
):
    """
    Возвращает текущий сегмент пользователя
    """
    segment = session.query(UserSegment).filter(
        UserSegment.user_id == user_id,
        UserSegment.valid_to.is_(None)
    ).first()
    
    if not segment:
        return {
            "user_id": user_id,
            "segment": "unclassified",
            "message": "Пользователь еще не классифицирован"
        }
    
    return {
        "user_id": user_id,
        "segment": segment.segment_name,
        "confidence": segment.segment_score,
        "criteria": segment.criteria,
        "classified_at": segment.valid_from
    }


@recommendation_router.get("/intelligence/segment-stats")
async def get_segment_statistics(
    session: Session = Depends(get_session)
):
    """
    Возвращает статистику по сегментам пользователей
    """
    stats = session.query(
        UserSegment.segment_name,
        func.count().label('count')
    ).filter(
        UserSegment.valid_to.is_(None)
    ).group_by(
        UserSegment.segment_name
    ).all()
    
    total = sum(s.count for s in stats)
    
    return {
        "total_users": total,
        "segments": [
            {
                "name": s.segment_name,
                "count": s.count,
                "percentage": round(s.count / total * 100, 2) if total > 0 else 0
            }
            for s in stats
        ]
    }


# 3. ЭНДПОИНТЫ ДЛЯ АНАЛИТИКИ

@recommendation_router.post("/intelligence/calculate-analytics")
async def calculate_analytics(
    background_tasks: BackgroundTasks,  # Сначала без default
    session: Session = Depends(get_session),  # Потом с default
    target_date: Optional[str] = Query(None, description="Дата в формате YYYY-MM-DD")  # Потом с default
):
    """
    Рассчитывает ежедневную аналитику эффективности рекомендаций
    """
    def task():
        algo = RecommendationAlgorithms(session)
        if target_date:
            calc_date = date.fromisoformat(target_date)
        else:
            calc_date = None
        count = algo.compute_daily_analytics(calc_date)
        print(f"Аналитика рассчитана: {count} записей")
    
    background_tasks.add_task(task)
    
    return {
        "message": f"Расчет аналитики запущен для даты {target_date or 'вчера'}",
        "status": "processing"
    }


@recommendation_router.get("/intelligence/analytics-dashboard")
async def get_analytics_dashboard(
    period: str = Query("week", pattern="^(day|week|month)$"),
    session: Session = Depends(get_session)
):
    """
    Возвращает дашборд с метриками эффективности рекомендаций
    """
    # Определяем период
    today = date.today()
    if period == "day":
        start_date = today - timedelta(days=1)
    elif period == "week":
        start_date = today - timedelta(days=7)
    else:  # month
        start_date = today - timedelta(days=30)
    
    # Получаем данные
    analytics = session.query(RecommendationAnalytics).filter(
        RecommendationAnalytics.date >= start_date
    ).order_by(
        RecommendationAnalytics.date
    ).all()
    
    # Агрегируем
    total_impressions = sum(a.impressions for a in analytics)
    total_clicks = sum(a.clicks for a in analytics)
    total_orders = sum(a.orders_from_recommendations for a in analytics)
    total_revenue = sum(a.revenue_from_recommendations for a in analytics)
    
    avg_ctr = (total_clicks / total_impressions * 100) if total_impressions > 0 else 0
    avg_conversion = (total_orders / total_impressions * 100) if total_impressions > 0 else 0
    
    return {
        "period": period,
        "date_range": {
            "from": start_date.isoformat(),
            "to": today.isoformat()
        },
        "summary": {
            "total_impressions": total_impressions,
            "total_clicks": total_clicks,
            "total_orders": total_orders,
            "total_revenue": total_revenue,
            "avg_ctr": round(avg_ctr, 2),
            "avg_conversion": round(avg_conversion, 2)
        },
        "daily": [
            {
                "date": a.date.isoformat(),
                "algorithm": a.algorithm,
                "impressions": a.impressions,
                "clicks": a.clicks,
                "ctr": a.ctr,
                "orders": a.orders_from_recommendations,
                "conversion": a.conversion_rate,
                "revenue": a.revenue_from_recommendations
            }
            for a in analytics
        ]
    }


# 4. ЭНДПОИНТЫ ДЛЯ ПРОГНОЗИРОВАНИЯ

@recommendation_router.post("/intelligence/forecast-demand")
async def forecast_demand(
    background_tasks: BackgroundTasks,         
    session: Session = Depends(get_session),   
    days_ahead: int = Query(7, ge=1, le=30)    
):
    """
    Генерирует прогноз спроса на блюда на указанное количество дней
    """
    def task():
        algo = RecommendationAlgorithms(session)
        count = algo.forecast_demand(days_ahead)
        print(f"Прогноз сгенерирован: {count} записей")
    
    background_tasks.add_task(task)
    
    return {
        "message": f"Генерация прогноза на {days_ahead} дней запущена",
        "status": "processing"
    }


@recommendation_router.get("/intelligence/popular-hours/{restaurant_id}")
async def get_popular_hours(
    restaurant_id: int = Path(..., gt=0),
    session: Session = Depends(get_session),  # Перемещаем сюда
    date_from: Optional[str] = Query(None, description="Начало периода (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(None, description="Конец периода (YYYY-MM-DD)")
):
    """
    Возвращает прогноз популярных часов для ресторана
    """
    # Получаем прогнозы для блюд ресторана
    query = session.query(
        DemandForecast.forecast_hour,
        func.avg(DemandForecast.predicted_orders).label('avg_orders')
    ).filter(
        DemandForecast.restaurant_id == restaurant_id
    )
    
    if date_from:
        query = query.filter(DemandForecast.forecast_date >= date.fromisoformat(date_from))
    if date_to:
        query = query.filter(DemandForecast.forecast_date <= date.fromisoformat(date_to))
    
    hourly_forecast = query.group_by(
        DemandForecast.forecast_hour
    ).order_by(
        DemandForecast.forecast_hour
    ).all()
    
    return {
        "restaurant_id": restaurant_id,
        "hourly_forecast": [
            {
                "hour": h.forecast_hour,
                "avg_predicted_orders": round(h.avg_orders, 1)
            }
            for h in hourly_forecast
        ]
    }


@recommendation_router.get("/intelligence/dish-forecast/{dish_id}")
async def get_dish_forecast(
    dish_id: int = Path(..., gt=0),
    days: int = Query(7, ge=1, le=30),
    session: Session = Depends(get_session)
):
    """
    Возвращает прогноз спроса для конкретного блюда
    """
    today = date.today()
    forecasts = session.query(DemandForecast).filter(
        DemandForecast.dish_id == dish_id,
        DemandForecast.forecast_date >= today,
        DemandForecast.forecast_date <= today + timedelta(days=days)
    ).order_by(
        DemandForecast.forecast_date,
        DemandForecast.forecast_hour
    ).all()
    
    return {
        "dish_id": dish_id,
        "forecasts": [
            {
                "date": f.forecast_date.isoformat(),
                "hour": f.forecast_hour,
                "predicted_orders": f.predicted_orders,
                "confidence_lower": f.confidence_lower,
                "confidence_upper": f.confidence_upper
            }
            for f in forecasts
        ]
    }

# ========== HELPER FUNCTIONS ==========

async def update_dish_popularity(dish_id: int, interaction: Optional[UserInteraction], session: Session, force: bool = False):
    """Обновить статистику популярности блюда"""
    
    popularity = session.query(DishPopularity).filter(DishPopularity.dish_id == dish_id).first()
    
    if not popularity:
        # Создаем новую запись
        restaurant_id = interaction.restaurant_id if interaction else 0
        popularity = DishPopularity(
            dish_id=dish_id,
            restaurant_id=restaurant_id
        )
        session.add(popularity)
    
    if force:
        # Пересчитываем всю статистику с нуля
        stats = session.query(
            func.count().filter(UserInteraction.interaction_type == InteractionType.VIEW).label('views'),
            func.count().filter(UserInteraction.interaction_type == InteractionType.ADD_TO_CART).label('carts'),
            func.count().filter(UserInteraction.interaction_type == InteractionType.ORDER).label('orders'),
            func.count().filter(UserInteraction.interaction_type == InteractionType.REMOVE_FROM_CART).label('cancels'),
            func.avg(UserInteraction.rating).filter(UserInteraction.rating.isnot(None)).label('avg_rating')
        ).filter(UserInteraction.dish_id == dish_id).first()
        
        popularity.view_count = stats.views or 0
        popularity.cart_count = stats.carts or 0
        popularity.order_count = stats.orders or 0
        popularity.cancel_count = stats.cancels or 0
        popularity.avg_rating = stats.avg_rating or 0.0
        
    elif interaction:
        # Инкрементальное обновление
        if interaction.interaction_type == InteractionType.VIEW:
            popularity.view_count += 1
        elif interaction.interaction_type == InteractionType.ADD_TO_CART:
            popularity.cart_count += 1
        elif interaction.interaction_type == InteractionType.ORDER:
            popularity.order_count += 1
        elif interaction.interaction_type == InteractionType.REMOVE_FROM_CART:
            popularity.cancel_count += 1
        elif interaction.interaction_type == InteractionType.RATING and interaction.rating:
            # Пересчитываем средний рейтинг
            total_rating = (popularity.avg_rating * popularity.rating_count) + interaction.rating
            popularity.rating_count += 1
            popularity.avg_rating = total_rating / popularity.rating_count
    
    # Обновляем конверсию
    if popularity.view_count > 0:
        popularity.conversion_rate = (popularity.order_count / popularity.view_count) * 100
    
    popularity.last_updated = datetime.now()
    session.commit()

async def get_popular_fallback(user_id: int, limit: int, category: Optional[str], session: Session):
    """Вернуть популярные блюда для новых пользователей"""
    popular = session.query(DishPopularity).filter(
        DishPopularity.order_count > 0
    ).order_by(desc(DishPopularity.order_count)).limit(limit).all()
    
    recommendations = [
        RecommendedDish(
            dish_id=p.dish_id,
            restaurant_id=p.restaurant_id,
            score=p.order_count,
            reason="Популярное блюдо"
        ) for p in popular
    ]
    
    return RecommendationResponse(
        user_id=user_id,
        recommendations=recommendations,
        generated_at=datetime.now(),
        algorithm="popular_fallback",
        personalized=False
    )