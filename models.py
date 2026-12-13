# models.py - Bảng users và orders (SQLAlchemy ORM)
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func
from database import Base

class User(Base):
    __tablename__ = "users"
    user_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="user")
    reset_code = Column(String(10), nullable=True)
    reset_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Order(Base):
    __tablename__ = "orders"
    order_id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    customer_name = Column(String(150), nullable=False, index=True)
    product_description = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False, default="Medium", index=True)
    status = Column(String(30), nullable=False, default="Pending", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
