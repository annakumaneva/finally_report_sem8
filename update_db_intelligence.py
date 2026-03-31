# update_db_intelligence.py
from database.connection import engine, Base
from models.intelligence_models import (
    UserSimilarity, ItemSimilarity, 
    RecommendationAnalytics, UserSegment,
    DemandForecast
)
from models.user import User  # Импортируем модель User
from models.recommendation import UserInteraction, DishPopularity, RecommendationCache  # Импортируем другие модели

print("=" * 60)
print("ДОБАВЛЕНИЕ ТАБЛИЦ ДЛЯ ФУНКЦИЙ ИНТЕЛЛЕКТУАЛИЗАЦИИ")
print("=" * 60)

# Сначала создаем таблицу users, если ее нет
print("\n0. Проверка таблицы users...")
User.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Таблица users проверена/создана")

# Теперь создаем новые таблицы
print("\n1. Создание таблицы user_similarity...")
UserSimilarity.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Готово")

print("\n2. Создание таблицы item_similarity...")
ItemSimilarity.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Готово")

print("\n3. Создание таблицы recommendation_analytics...")
RecommendationAnalytics.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Готово")

print("\n4. Создание таблицы user_segments...")
UserSegment.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Готово")

print("\n5. Создание таблицы demand_forecast...")
DemandForecast.__table__.create(bind=engine, checkfirst=True)
print("   ✅ Готово")

print("\n" + "=" * 60)
print("🎉 ВСЕ ТАБЛИЦЫ УСПЕШНО СОЗДАНЫ!")
print("=" * 60)