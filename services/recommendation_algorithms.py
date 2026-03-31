# services/recommendation_algorithms.py
import math
import random
import logging
from collections import defaultdict
from datetime import datetime, timedelta, date
from typing import List, Dict, Tuple, Optional, Any

from sqlalchemy.orm import Session
from sqlalchemy import func, and_, desc, case

from models.recommendation import UserInteraction, DishPopularity, RecommendationCache
from models.intelligence_models import (
    UserSimilarity, ItemSimilarity, 
    RecommendationAnalytics, UserSegment,
    DemandForecast
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class RecommendationAlgorithms:
    
    def __init__(self, session: Session):
        self.session = session
    
    # ========== 1. РАСЧЕТ ПОХОЖЕСТИ ПОЛЬЗОВАТЕЛЕЙ ==========
    
    def compute_user_similarity(self, limit_users: int = 1000):
        """
        Рассчитывает похожесть между пользователями на основе их заказов
        Используется косинусная мера
        """
        logger.info("Начинаем расчет похожести пользователей...")
        
        # Отладочная информация - проверяем пользователей
        sample_users = self.session.query(UserInteraction.user_id).distinct().limit(5).all()
        logger.info(f"Пример пользователей: {[u[0] for u in sample_users]}")
        
        # Проверяем типы взаимодействий
        interaction_types = self.session.query(
            UserInteraction.interaction_type, 
            func.count().label('count')
        ).group_by(UserInteraction.interaction_type).all()
        logger.info(f"Типы взаимодействий: {[(t[0], t[1]) for t in interaction_types]}")
        
        # Получаем активных пользователей
        active_users = self.session.query(
            UserInteraction.user_id,
            func.count().label('interaction_count')
        ).filter(
            UserInteraction.interaction_type.in_(['order', 'add_to_cart', 'view'])
        ).group_by(
            UserInteraction.user_id
        ).having(
            func.count() > 1
        ).order_by(
            desc('interaction_count')
        ).limit(limit_users).all()
        
        user_ids = [u.user_id for u in active_users]
        logger.info(f"Найдено пользователей: {len(user_ids)}")
        
        if len(user_ids) < 2:
            logger.warning("Недостаточно пользователей для расчета")
            return 0
        
        # Строим матрицу "пользователь-блюдо"
        user_item_matrix = defaultdict(dict)
        
        # Получаем все взаимодействия этих пользователей
        interactions = self.session.query(UserInteraction).filter(
            UserInteraction.user_id.in_(user_ids)
        ).all()
        
        logger.info(f"Всего взаимодействий: {len(interactions)}")
        
        for inter in interactions:
            # Вес: заказ = 1.0, добавление = 0.7, просмотр = 0.3
            if inter.interaction_type == 'order':
                weight = 1.0
            elif inter.interaction_type == 'add_to_cart':
                weight = 0.7
            elif inter.interaction_type == 'view':
                weight = 0.3
            else:
                weight = 0.1
                
            user_item_matrix[inter.user_id][inter.dish_id] = weight
        
        # Очищаем старые данные
        self.session.query(UserSimilarity).delete()
        self.session.commit()
        
        # Рассчитываем попарную похожесть
        count = 0
        total_pairs = 0
        
        for i in range(len(user_ids)):
            for j in range(i+1, len(user_ids)):
                total_pairs += 1
                u1 = user_ids[i]
                u2 = user_ids[j]
                
                # Получаем векторы предпочтений
                items1 = user_item_matrix.get(u1, {})
                items2 = user_item_matrix.get(u2, {})
                
                if not items1 or not items2:
                    continue
                
                # Находим общие блюда
                common_items = set(items1.keys()) & set(items2.keys())
                
                if len(common_items) < 1:
                    continue
                
                # Строим векторы для общих блюд
                vec1 = [items1[item] for item in common_items]
                vec2 = [items2[item] for item in common_items]
                
                # Косинусное сходство
                similarity = self._cosine_similarity(vec1, vec2)
                
                if similarity > 0.01:
                    sim_record = UserSimilarity(
                        user_id_1=u1,
                        user_id_2=u2,
                        similarity_score=similarity,
                        based_on="combined",
                        common_items=len(common_items)
                    )
                    self.session.add(sim_record)
                    count += 1
                    
                    if count % 100 == 0:
                        self.session.commit()
                        logger.info(f"Добавлено {count} записей похожести")
        
        self.session.commit()
        logger.info(f"✅ Расчет похожести завершен. Всего пар: {total_pairs}, добавлено: {count} записей")
        
        return count
    
    # ========== 2. РАСЧЕТ ПОХОЖЕСТИ БЛЮД ==========
    
    def compute_item_similarity(self, limit_dishes: int = 500):
        """
        Рассчитывает похожесть между блюдами на основе совместных заказов
        Используется метрика Жаккара
        """
        logger.info("Начинаем расчет похожести блюд...")
        
        # Получаем блюда, которые хоть раз заказывали
        popular_dishes = self.session.query(
            UserInteraction.dish_id,
            func.count().label('order_count')
        ).filter(
            UserInteraction.interaction_type == 'order'
        ).group_by(
            UserInteraction.dish_id
        ).having(
            func.count() > 0
        ).order_by(
            desc('order_count')
        ).limit(limit_dishes).all()
        
        dish_ids = [d.dish_id for d in popular_dishes]
        logger.info(f"Найдено блюд с заказами: {len(dish_ids)}")
        
        if len(dish_ids) < 2:
            logger.warning("Недостаточно блюд для расчета")
            return 0
        
        # Строим матрицу "блюдо-пользователи"
        dish_user_matrix = defaultdict(set)
        
        # Получаем все заказы
        orders = self.session.query(UserInteraction).filter(
            UserInteraction.interaction_type == 'order'
        ).all()
        
        logger.info(f"Всего заказов: {len(orders)}")
        
        for order in orders:
            dish_user_matrix[order.dish_id].add(order.user_id)
        
        # Очищаем старые данные
        self.session.query(ItemSimilarity).delete()
        self.session.commit()
        
        # Рассчитываем попарную похожесть
        count = 0
        total_pairs = 0
        
        for i in range(len(dish_ids)):
            for j in range(i+1, len(dish_ids)):
                total_pairs += 1
                d1 = dish_ids[i]
                d2 = dish_ids[j]
                
                users1 = dish_user_matrix.get(d1, set())
                users2 = dish_user_matrix.get(d2, set())
                
                if len(users1) == 0 or len(users2) == 0:
                    continue
                
                intersection = len(users1 & users2)
                union = len(users1 | users2)
                
                if union == 0:
                    continue
                
                similarity = intersection / union
                
                if similarity > 0:
                    sim_record = ItemSimilarity(
                        dish_id_1=d1,
                        dish_id_2=d2,
                        similarity_score=similarity,
                        co_occurrence_count=intersection,
                        based_on="co_occurrence"
                    )
                    self.session.add(sim_record)
                    count += 1
                    
                    if count % 100 == 0:
                        self.session.commit()
                        logger.info(f"Добавлено {count} записей похожести блюд")
        
        self.session.commit()
        logger.info(f"✅ Расчет похожести блюд завершен. Всего пар: {total_pairs}, добавлено: {count} записей")
        
        return count
    
    # ========== 3. СЕГМЕНТАЦИЯ ПОЛЬЗОВАТЕЛЕЙ ==========
    
    def segment_users(self):
        """
        Классифицирует пользователей по сегментам на основе их поведения
        """
        logger.info("Начинаем сегментацию пользователей...")
        
        # Деактивируем старые сегменты
        self.session.query(UserSegment).filter(
            UserSegment.valid_to.is_(None)
        ).update({"valid_to": datetime.now()})
        
        # Получаем статистику по пользователям
        user_stats = self.session.query(
            UserInteraction.user_id,
            func.count().label('total_interactions'),
            func.sum(
                case(
                    (UserInteraction.interaction_type == 'order', 1),
                    else_=0
                )
            ).label('order_count'),
            func.sum(
                case(
                    (UserInteraction.interaction_type == 'add_to_cart', 1),
                    else_=0
                )
            ).label('cart_count'),
            func.max(UserInteraction.timestamp).label('last_activity')
        ).group_by(
            UserInteraction.user_id
        ).all()
        
        now = datetime.now()
        count = 0
        
        for stats in user_stats:
            user_id = stats.user_id
            total = stats.total_interactions or 0
            orders = stats.order_count or 0
            carts = stats.cart_count or 0
            last_activity = stats.last_activity
            
            # Определяем сегмент
            if not last_activity:
                segment = "inactive"
                score = 0.0
            else:
                days_since_last = (now - last_activity).days
                
                if days_since_last > 30:
                    segment = "churned"
                    score = 0.2
                elif total < 5:
                    segment = "new"
                    score = 0.5
                elif orders > 10:
                    segment = "active"
                    score = 0.9
                elif orders > 20:
                    segment = "vip"
                    score = 1.0
                elif carts > orders * 2:
                    segment = "browser"
                    score = 0.6
                else:
                    segment = "regular"
                    score = 0.7
                
                # Специальные сегменты
                if orders > 5:
                    unique_dishes = self.session.query(UserInteraction.dish_id).filter(
                        UserInteraction.user_id == user_id,
                        UserInteraction.interaction_type == 'order'
                    ).distinct().count()
                    
                    if unique_dishes > 10:
                        segment = "gourmet"
                        score = 0.95
            
            # Сохраняем сегмент
            segment_record = UserSegment(
                user_id=user_id,
                segment_name=segment,
                segment_score=score,
                criteria={
                    "total_interactions": total,
                    "orders": orders,
                    "carts": carts,
                    "days_since_last": (now - last_activity).days if last_activity else None
                }
            )
            self.session.add(segment_record)
            count += 1
            
            if count % 100 == 0:
                self.session.commit()
                logger.info(f"Обработано {count} пользователей")
        
        self.session.commit()
        logger.info(f"✅ Сегментация завершена. Обработано {count} пользователей")
        
        return count
    
    # ========== 4. АНАЛИТИКА ЭФФЕКТИВНОСТИ ==========
    
    def compute_daily_analytics(self, target_date: date = None):
        """
        Рассчитывает ежедневную аналитику эффективности рекомендаций
        """
        if target_date is None:
            target_date = date.today() - timedelta(days=1)
        
        logger.info(f"Рассчитываем аналитику за {target_date}")
        
        cache_stats = self.session.query(
            RecommendationCache.algorithm,
            func.sum(RecommendationCache.times_shown).label('total_shown'),
            func.sum(RecommendationCache.times_clicked).label('total_clicks')
        ).filter(
            func.date(RecommendationCache.generated_at) == target_date
        ).group_by(
            RecommendationCache.algorithm
        ).all()
        
        analytics_data = defaultdict(lambda: {
            'impressions': 0,
            'clicks': 0,
            'orders': 0,
            'revenue': 0
        })
        
        for stat in cache_stats:
            algo = stat.algorithm or 'unknown'
            analytics_data[algo]['impressions'] = stat.total_shown or 0
            analytics_data[algo]['clicks'] = stat.total_clicks or 0
        
        count = 0
        for algorithm, data in analytics_data.items():
            impressions = data['impressions']
            clicks = data['clicks']
            orders = data['orders']
            
            ctr = (clicks / impressions * 100) if impressions > 0 else 0
            conversion = (orders / impressions * 100) if impressions > 0 else 0
            
            analytics = RecommendationAnalytics(
                date=target_date,
                algorithm=algorithm,
                impressions=impressions,
                clicks=clicks,
                ctr=ctr,
                orders_from_recommendations=orders,
                conversion_rate=conversion,
                revenue_from_recommendations=data['revenue']
            )
            self.session.add(analytics)
            count += 1
        
        self.session.commit()
        logger.info(f"✅ Аналитика за {target_date} сохранена. Обработано {count} алгоритмов")
        
        return count
    
    # ========== 5. ПРОГНОЗИРОВАНИЕ СПРОСА ==========
    
    def forecast_demand(self, days_ahead: int = 7):
        """
        Прогнозирует спрос на блюда на основе исторических данных
        Используется простое скользящее среднее
        """
        logger.info(f"Генерируем прогноз спроса на {days_ahead} дней")
        
        popular_dishes = self.session.query(DishPopularity.dish_id).filter(
            DishPopularity.order_count > 1
        ).limit(50).all()
        
        dish_ids = [d.dish_id for d in popular_dishes]
        logger.info(f"Блюд для прогноза: {len(dish_ids)}")
        
        forecast_date = date.today()
        count = 0
        
        for dish_id in dish_ids:
            history = self.session.query(
                func.date(UserInteraction.timestamp).label('order_date'),
                func.extract('hour', UserInteraction.timestamp).label('hour'),
                func.count().label('orders')
            ).filter(
                UserInteraction.dish_id == dish_id,
                UserInteraction.interaction_type == 'order',
                UserInteraction.timestamp >= (datetime.now() - timedelta(days=30))
            ).group_by(
                'order_date', 'hour'
            ).all()
            
            if not history:
                continue
            
            hourly_stats = defaultdict(list)
            for h in history:
                hour = int(h.hour)
                hourly_stats[hour].append(h.orders)
            
            for day_offset in range(1, days_ahead + 1):
                pred_date = forecast_date + timedelta(days=day_offset)
                
                for hour in range(6, 23):
                    if hour in hourly_stats:
                        values = hourly_stats[hour][-7:]
                        predicted = sum(values) / len(values)
                        
                        predicted = max(0, predicted * (0.8 + 0.4 * random.random()))
                        
                        forecast = DemandForecast(
                            dish_id=dish_id,
                            restaurant_id=1,
                            forecast_date=pred_date,
                            forecast_hour=hour,
                            predicted_orders=round(predicted, 1),
                            confidence_lower=round(predicted * 0.7, 1),
                            confidence_upper=round(predicted * 1.3, 1)
                        )
                        self.session.add(forecast)
                        count += 1
            
            if count % 100 == 0:
                self.session.commit()
        
        self.session.commit()
        logger.info(f"✅ Прогноз сгенерирован. Добавлено {count} записей")
        
        return count
    
    # ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==========
    
    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        """Вычисляет косинусное сходство между двумя векторами"""
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0
        
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        norm1 = math.sqrt(sum(a * a for a in vec1))
        norm2 = math.sqrt(sum(b * b for b in vec2))
        
        if norm1 == 0 or norm2 == 0:
            return 0
        
        result = dot_product / (norm1 * norm2)
        return max(0, min(1, result))