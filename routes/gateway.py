from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy import select
from sqlalchemy.orm import Session
from database.connection import get_session
from models.restaurant import Restaurant
from models.menu import MenuItem
from schemas.gateway import (
    RestaurantCreate, RestaurantResponse,
    MenuItemCreate, MenuItemResponse,
    OrderCreatePublic, OrderPublicResponse,  # ✅ Новые!
    OrderItemCreate
)
from models.order import Order, OrderItem, OrderStatus 
from datetime import datetime
from typing import List
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy import func

gateway_router = APIRouter(prefix="/api", tags=["Gateway"])

# 1. 🏪 Все рестораны
@gateway_router.get("/restaurants")
async def get_restaurants(session: Session = Depends(get_session)):
    restaurants = session.execute(select(Restaurant)).scalars().all()
    return [{"id": r.id, "name": r.name, "address": r.address or "", "phone": r.phone or "", "rating": float(r.rating or 0), "delivery_time": int(r.delivery_time or 30)} for r in restaurants]

# 2. 🏪 Один ресторан
@gateway_router.get("/restaurants/{restaurant_id}")
async def get_restaurant(restaurant_id: int, session: Session = Depends(get_session)):
    restaurant = session.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Ресторан не найден")
    return restaurant

# 3. 🍽️ Меню ресторана
@gateway_router.get("/menu/{restaurant_id}")
async def get_menu(restaurant_id: int, session: Session = Depends(get_session)):
    menu_items = session.execute(
        select(MenuItem).where(MenuItem.restaurant_id == restaurant_id)
    ).scalars().all()
    return [{"id": m.id, "name": m.name, "price": float(m.price), "category": m.category} for m in menu_items]

# 4. ➕ Создать ресторан (админ)
@gateway_router.post("/restaurants", response_model=RestaurantResponse, status_code=201)
async def create_restaurant(restaurant: RestaurantCreate, session: Session = Depends(get_session)):
    db_restaurant = Restaurant(**restaurant.dict())
    session.add(db_restaurant)
    session.commit()
    session.refresh(db_restaurant)
    return db_restaurant

# 5. ➕ Создать блюдо
@gateway_router.post("/menu", response_model=MenuItemResponse, status_code=201)
async def create_menu_item(menu_item: MenuItemCreate, session: Session = Depends(get_session)):
    restaurant = session.get(Restaurant, menu_item.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Ресторан не найден")
    db_menu_item = MenuItem(**menu_item.dict())
    session.add(db_menu_item)
    session.commit()
    session.refresh(db_menu_item)
    return db_menu_item

# 6. 🛒 Создать заказ (БЕЗ АВТОРИЗАЦИИ!)
@gateway_router.post("/orders", status_code=201)
async def create_order(
    order_data: dict,  # ✅ ПРОСТО dict!
    session: Session = Depends(get_session)
):
    from models.order import Order, OrderItem, OrderStatus
    
    # Валидация вручную
    required = ["restaurant_id", "items", "customer_name", "customer_phone", "customer_address", "total_amount"]
    for field in required:
        if field not in order_data:
            raise HTTPException(400, f"Отсутствует поле: {field}")
    
    db_order = Order(
        user_id=1,
        restaurant_id=order_data["restaurant_id"],
        total_amount=float(order_data["total_amount"]),
        customer_name=order_data["customer_name"],
        customer_phone=order_data["customer_phone"],
        customer_address=order_data["customer_address"],
        status=OrderStatus.PENDING.value
    )
    session.add(db_order)
    session.commit()
    session.refresh(db_order)
    
    # Позиции
    for item in order_data.get("items", []):
        db_item = OrderItem(
            order_id=db_order.id,
            menu_item_id=item["menu_item_id"],
            quantity=item["quantity"],
            price=float(item["price"])
        )
        session.add(db_item)
    
    session.commit()
    
    return {
        "id": db_order.id,
        "status": "pending",
        "total_amount": float(db_order.total_amount),
        "customer_name": db_order.customer_name,
        "message": "✅ Заказ создан!"
    }


# 7. 📋 Все заказы
@gateway_router.get("/orders")
async def get_orders(session: Session = Depends(get_session)):
    from models.order import Order, OrderItem
    orders = session.execute(select(Order)).scalars().all()
    result = []
    for order in orders:
        items = session.execute(select(OrderItem).where(OrderItem.order_id == order.id)).scalars().all()
        result.append({
            "id": order.id, "status": order.status, "total_amount": float(order.total_amount),
            "customer_name": order.customer_name, "items_count": len(items)
        })
    return result

# 8. 🔔 Уведомления
@gateway_router.get("/notifications")
async def get_notifications(session: Session = Depends(get_session)):
    orders = session.execute(select(Order).order_by(Order.id.desc()).limit(10)).scalars().all()
    return [{"order_id": o.id, "status": o.status, "message": f"Заказ #{o.id}: {o.status}"} for o in orders]

# 9. ⭐ Оценить заказ
@gateway_router.post("/rating/{order_id}")
async def rate_order(order_id: int, data: dict, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Заказ не найден")
    
    restaurant = session.get(Restaurant, order.restaurant_id)
    if restaurant:
        rating = data.get("rating", 5)
        restaurant.rating = ((restaurant.rating or 0) * 0.9 + rating * 0.1)
        session.commit()
    
    return {"message": "Спасибо!", "new_rating": round(restaurant.rating, 1)}

# 10. 🎁 Купоны
@gateway_router.get("/coupons")
async def get_coupons():
    return [{"code": "FIRST10", "discount": "10%"}, {"code": "SUSHI15", "discount": "15%"}]

@gateway_router.post("/coupons/apply")
async def apply_coupon(data: dict):
    valid = {"FIRST10": 0.10, "SUSHI15": 0.15}
    discount = valid.get(data.get("coupon_code", "").upper(), 0)
    return {"valid": discount > 0, "discount": f"{discount*100}%"}

# 11. 📊 Статистика
@gateway_router.get("/stats")
async def get_stats(session: Session = Depends(get_session)):
    result = session.execute(select(func.count(), func.sum(Order.total_amount))).first()
    orders_count, total_spent = result
    return {
        "total_orders": int(orders_count or 0),
        "total_spent": float(total_spent or 0),
        "avg_check": round(float(total_spent or 0) / max(orders_count or 1, 1), 2)
    }

# 12. 🚚 Трекинг доставки
@gateway_router.get("/delivery/track/{order_id}")
async def track_delivery(order_id: int, session: Session = Depends(get_session)):
    order = session.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Заказ не найден")
    
    status_map = {"pending": "👨‍🍳 Готовим", "ready": "📦 Готов", "in_delivery": "🚗 В пути", "delivered": "✅ Доставлен"}
    return {"status": order.status, "text": status_map.get(order.status, "В обработке"), "eta": "15 мин"}

# 13. 🔍 БД дамп
@gateway_router.get("/db-dump")
async def db_dump(session: Session = Depends(get_session)):
    restaurants = session.execute(select(Restaurant)).scalars().all()
    menu_items = session.execute(select(MenuItem)).scalars().all()
    orders = session.execute(select(Order)).scalars().all()
    return {
        "stats": {"restaurants": len(restaurants), "menu": len(menu_items), "orders": len(orders)},
        "sample": {"first_restaurant": restaurants[0].name if restaurants else None}
    }
