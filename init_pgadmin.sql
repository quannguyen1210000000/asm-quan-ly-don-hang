-- File SQL tham khảo để tạo nhanh Database & xem cấu trúc bảng trong pgAdmin 4
-- Bước 1: Tạo database tên fastapi_db trong pgAdmin (chuột phải Databases -> Create -> Database -> fastapi_db)
-- Bước 2: (Tùy chọn) Mở Query Tool của fastapi_db và chạy đoạn dưới, hoặc chỉ cần chạy uvicorn main:app (FastAPI sẽ tự tạo bảng & nạp dữ liệu).

CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(120) UNIQUE NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user',
    reset_code VARCHAR(10),
    reset_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS orders (
    order_id SERIAL PRIMARY KEY,
    customer_name VARCHAR(150) NOT NULL,
    product_description TEXT NOT NULL,
    priority VARCHAR(20) NOT NULL DEFAULT 'Medium',
    status VARCHAR(30) NOT NULL DEFAULT 'Pending',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_orders_customer_name ON orders (customer_name);
CREATE INDEX IF NOT EXISTS ix_orders_priority ON orders (priority);
CREATE INDEX IF NOT EXISTS ix_orders_status ON orders (status);
