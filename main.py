# main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from fastapi import Cookie

# Импорты для работы с БД
from database.connection import create_tables, get_session

# Импорты для роутеров
from routes.gateway import gateway_router
from routes.auth import auth_router
from routes.recommendation import recommendation_router

# Импорты для аутентификации (если нужны)
from auth import get_current_active_user, get_password_hash
from models.user import User


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Создание таблиц при запуске приложения"""
    create_tables()
    yield


# Создаем приложение
app = FastAPI(
    title="FoodDelivery API", 
    version="1.0",
    lifespan=lifespan
)


# ✅ Настройка CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ✅ Шаблоны (если используются)
templates = Jinja2Templates(directory="templates")


# ✅ Статические файлы
app.mount("/static", StaticFiles(directory="static"), name="static")


# ✅ Подключение роутеров
app.include_router(gateway_router)
app.include_router(auth_router)
app.include_router(recommendation_router)


# ✅ ГЛАВНАЯ СТРАНИЦА
@app.get("/")
async def index(request: Request):
    admin_param = request.query_params.get('admin')
    
    if admin_param == '1':
        # 👑 АДМИН
        return templates.TemplateResponse("index.html", {"request": request})
    else:
        # 👤 КЛИЕНТ
        return templates.TemplateResponse("client-index.html", {"request": request})


# ✅ ДОПОЛНИТЕЛЬНЫЕ СТРАНИЦЫ
@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request):
    """Админ панель"""
    return templates.TemplateResponse("admin.html", {"request": request})


@app.get("/order", response_class=HTMLResponse)
async def order_page(request: Request):
    """Страница заказа"""
    return templates.TemplateResponse("order.html", {"request": request})


@app.get("/catalog", response_class=HTMLResponse)
async def catalog_page():
    """Страница каталога"""
    with open("templates/catalog.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/profile")
async def profile(current_user: User = Depends(get_current_active_user)):
    """Получение профиля пользователя"""
    return {"user": current_user.email, "role": current_user.role}


# ✅ ТОЧКА ВХОДА
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)