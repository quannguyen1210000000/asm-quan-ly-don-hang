# database.py - Kết nối PostgreSQL (pgAdmin local hoặc Cloud Supabase/Render)
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_PG_URL = "postgresql+psycopg2://postgres:mysecretpassword@localhost:5432/fastapi_db"
IS_CLOUD = bool(os.getenv("VERCEL") or os.getenv("RENDER"))
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if not DATABASE_URL or (IS_CLOUD and ("@localhost" in DATABASE_URL or "@127.0.0.1" in DATABASE_URL)):
    if IS_CLOUD:
        # Chưa gắn Cloud PostgreSQL -> tự dùng SQLite tạm để web chạy online ngay không lỗi localhost
        db_file = Path("/tmp/orders.db") if os.getenv("VERCEL") else (BASE_DIR / "orders.db")
        DATABASE_URL = f"sqlite:///{db_file.as_posix()}"
    else:
        DATABASE_URL = DEFAULT_PG_URL

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
elif "@localhost" in DATABASE_URL or "@127.0.0.1" in DATABASE_URL or ("@dpg-" in DATABASE_URL and ".render.com" not in DATABASE_URL):
    # PostgreSQL local (pgAdmin) hoặc Render Internal DB (không ép SSL)
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
else:
    # PostgreSQL Cloud External (Supabase / Neon / Render External)
    connect_args = {"sslmode": "require"} if "sslmode=" not in DATABASE_URL else {}
    kw = {"poolclass": NullPool} if os.getenv("VERCEL") else {"pool_pre_ping": True}
    engine = create_engine(DATABASE_URL, connect_args=connect_args, **kw)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
