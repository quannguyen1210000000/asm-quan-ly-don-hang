# Hệ thống Quản lý & Phân loại Đơn hàng Thông minh (ASM Giai đoạn 2 — Model 1)

Ứng dụng web quản lý đơn hàng viết bằng **FastAPI + SQLAlchemy + Chart.js**, tích hợp đầy đủ các chức năng ASM Giai đoạn 2 và **duy nhất 1 mô hình Machine Learning (Model 1)** dự đoán, đánh giá và gợi ý xử lý đơn hàng.

---

## 1. Các chức năng đã hoàn thiện (ASM 2)

1. **Xem thông tin, Lọc theo điều kiện, Đăng nhập & Quên mật khẩu**:
   - Đăng ký tài khoản mới, Đăng nhập bằng `username` hoặc `email` (mã hóa mật khẩu bằng `PBKDF2-HMAC-SHA256`, xác thực phiên bằng Bearer Token ký `HMAC-SHA256`, tài khoản mẫu: `admin` / `admin123`).
   - **Quên mật khẩu 2 bước (OTP)**: Nhập `username`/`email` → tạo mã OTP 6 chữ số (hiệu lực 10 phút) → đặt lại mật khẩu mới.
   - Xem chi tiết đơn hàng, thêm/sửa/xóa, lọc đa điều kiện (`search`, `priority`, `status`, `date_from`, `date_to`), sắp xếp 6 kiểu, phân trang và nạp dữ liệu từ `orders_dataset.csv`.
2. **Thống kê & Vẽ biểu đồ trực quan**:
   - Endpoint `GET /api/orders/stats` thống kê tổng đơn, tỷ lệ `High`, tỷ lệ hoàn thành, phân bố theo `Priority`, `Status`, xu hướng theo tháng và Top 5 khách hàng.
   - Giao diện vẽ **3 biểu đồ Chart.js**: Doughnut (Priority), Bar (Status) và Line (Xu hướng theo tháng).
3. **Tích hợp Model 1 (Dự đoán, Đánh giá & Gợi ý)**:
   - **Thuật toán**: `TF-IDF (Unigram + Bigram) + Multinomial Naive Bayes` thuần Python (`ml_model.py`), lưu tại `models/priority_model.pkl` (nhẹ, không phụ thuộc thư viện C nặng, deploy mượt trên Vercel/Render).
   - **Đánh giá mô hình**: Chia tập 80/20 Stratified Hold-out từ `orders_dataset.csv`, hiển thị **Accuracy (~88.2%)**, **Macro F1 (~87.5%)**, Precision/Recall/F1 từng lớp (`High`, `Medium`, `Low`) và **Confusion Matrix 3×3**, hỗ trợ huấn luyện lại trực tiếp trên web.
   - **Dự đoán & Gợi ý**: Tự động dự đoán `priority` khi thêm đơn mới hoặc thử nhập mô tả bất kỳ, hiển thị xác suất 3 mức, từ khóa nhận diện, mức độ tin cậy và danh sách **gợi ý quy trình xử lý** cho nhân viên.
4. **Sẵn sàng kết nối pgAdmin (PostgreSQL) & đưa lên Online**:
   - Mặc định kết nối **PostgreSQL cục bộ qua pgAdmin 4** (`localhost:5432/fastapi_db`), tự động tạo 2 bảng `users`, `orders` và nạp sẵn dữ liệu từ `orders_dataset.csv` khi bảng trống.
   - Khi đưa lên Online, chỉ cần thay `DATABASE_URL` sang PostgreSQL Cloud (Supabase / Render / Neon); có sẵn cấu hình `vercel.json`, `render.yaml` và `GET /health`.

---

## 2. Bố cục thư mục dự án

```text
ASM/
├── main.py                # FastAPI Backend (Auth, Stats, Model 1 API, CRUD & Filter)
├── ml_model.py            # Model 1 duy nhất: Huấn luyện, Đánh giá, Dự đoán & Gợi ý
├── models/
│   └── priority_model.pkl # File mô hình Model 1 đã huấn luyện sẵn
├── database.py            # Kết nối PostgreSQL (pgAdmin local hoặc Cloud Supabase/Render)
├── init_pgadmin.sql       # File SQL tham khảo tạo bảng trực tiếp trên pgAdmin 4
├── models.py              # 2 bảng SQLAlchemy ORM: users & orders
├── schemas.py             # Validation dữ liệu vào bằng Pydantic v2
├── security.py            # Hash mật khẩu PBKDF2, Bearer Token, OTP, X-API-Key & Logging
├── static/
│   ├── style.css          # Giao diện CSS thuần (Sidebar quản trị, bảng, form)
│   └── app.js             # Xử lý Fetch API, biểu đồ Chart.js, đăng nhập & Model 1
├── templates/
│   └── index.html         # Khung trang HTML chính (Đăng nhập/Quên MK, Biểu đồ, Lọc đơn, Model 1)
├── orders_dataset.csv     # Tập dữ liệu mẫu (1.230 đơn hàng)
├── orders.db              # CSDL SQLite cục bộ
├── requirements.txt       # Danh sách thư viện Python gọn nhẹ
├── vercel.json            # Cấu hình Deploy lên Vercel
├── render.yaml            # Cấu hình Deploy lên Render
├── .env / .env.example    # Biến môi trường (DATABASE_URL, SECRET_API_KEY, AUTH_SECRET_KEY)
└── README.md              # Tài liệu dự án
```

---

## 3. Các Endpoint API chính

| Nhóm | Phương thức & Đường dẫn | Mô tả |
| :--- | :--- | :--- |
| Hệ thống | `GET /`, `GET /health` | Giao diện Web & kiểm tra trạng thái Server / DB / Model 1 |
| Tài khoản | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` | Đăng ký, đăng nhập và lấy thông tin phiên |
| Quên mật khẩu | `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` | Sinh OTP 6 chữ số & đặt lại mật khẩu mới |
| Thống kê | `GET /api/orders/stats` | Dữ liệu KPI & 3 biểu đồ (Priority, Status, Monthly Trend, Top Customers) |
| Model 1 (ML) | `POST /api/ml/predict`, `GET /api/ml/evaluation`, `POST /api/ml/retrain` | Dự đoán + gợi ý, xem bảng đánh giá & huấn luyện lại Model 1 |
| Đơn hàng | `GET/POST /api/orders`, `GET/PUT/DELETE /api/orders/{order_id}`, `POST /api/orders/seed` | CRUD, lọc đa điều kiện (kèm lọc ngày), phân trang & nạp CSV |

---

## 4. Hướng dẫn chạy Local với pgAdmin (PostgreSQL)

1. Mở **pgAdmin 4** → chuột phải `Databases` → `Create` → `Database...` → đặt tên **`fastapi_db`** → bấm **Save**.
2. Kiểm tra file `ASM/.env` và đổi lại mật khẩu PostgreSQL theo máy bạn (mặc định đang là `mysecretpassword`):
   ```env
   DATABASE_URL=postgresql://postgres:mysecretpassword@localhost:5432/fastapi_db
   ```
3. Cài thư viện (nếu chưa cài):
   ```bash
   cd ASM
   pip install -r requirements.txt
   ```
4. Khởi chạy server (FastAPI tự tạo 2 bảng `users`, `orders`, tạo tài khoản `admin`/`admin123` và tự nạp 1.230 đơn từ CSV vào pgAdmin):
   ```bash
   uvicorn main:app --reload
   ```
5. Mở trình duyệt tại `http://127.0.0.1:8000` (tài khoản mẫu: **`admin`** / **`admin123`**) hoặc Swagger API tại `http://127.0.0.1:8000/docs`. Vào pgAdmin → `fastapi_db` → `Schemas` → `public` → `Tables` sẽ thấy bảng `users` và `orders`.

---

## 5. Hướng dẫn đưa Web lên Online (Deploy)

### Cách 1: Deploy lên **Vercel** (Nhanh, miễn phí)
1. Đẩy thư mục `ASM/` lên một repository GitHub.
2. Vào [vercel.com](https://vercel.com) → **Add New Project** → Chọn repo vừa tạo.
3. Nếu repo chứa nhiều thư mục, chọn **Root Directory** là `ASM`.
4. Trong mục **Environment Variables**, thêm:
   - `DATABASE_URL`: chuỗi kết nối **Supabase Transaction Pooler (cổng 6543)** *(hoặc bỏ trống để chạy bản demo SQLite tạm trong `/tmp`)*.
   - `SECRET_API_KEY`: khóa bí mật API của bạn.
   - `AUTH_SECRET_KEY`: chuỗi ngẫu nhiên ký token đăng nhập.
5. Bấm **Deploy** → Truy cập link `.vercel.app` để sử dụng!

### Cách 2: Deploy lên **Render** (Khuyên dùng nếu muốn giữ ổn định như server truyền thống)
1. Đẩy thư mục `ASM/` lên GitHub.
2. Vào [render.com](https://render.com) → **New Web Service** → Kết nối repo GitHub.
3. Chọn **Root Directory**: `ASM`, **Build Command**: `pip install -r requirements.txt`, **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`.
4. Thêm các biến môi trường `DATABASE_URL`, `SECRET_API_KEY`, `AUTH_SECRET_KEY` rồi bấm **Deploy Web Service**.
