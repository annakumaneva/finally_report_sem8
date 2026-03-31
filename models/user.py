from sqlalchemy import Column, Integer, String, Boolean
from database.connection import Base
from typing import List
from enum import Enum

class UserRole(str, Enum):
    ADMIN = "admin"
    CLIENT = "client"
    RESTAURANT = "restaurant"
    COURIER = "courier"

class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String)
    role = Column(String, default=UserRole.CLIENT.value)
    is_active = Column(Boolean, default=True)
    
