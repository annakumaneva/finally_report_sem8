from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

SQLALCHEMY_DATABASE_URL = "sqlite:///food_delivery.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_tables():
    from models.restaurant import Restaurant
    from models.menu import MenuItem
    from models.order import Order, OrderItem
    from models.delivery import Delivery
    from models.payment import Payment
    from models.user import User
    
    Base.metadata.create_all(bind=engine)
