# main.py - FastAPI Backend (ASM Giai đoạn 2 - 9 chức năng & Model 1 ML)
import csv, random, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine, get_db
from ml_model import LABELS, OrderPriorityModel, load_or_train_model, strip_accents, train_and_save_model
from models import EmailHistory, Order, Product, User
from schemas import (
    AssistantRequest, EmailCreate, ForgotPasswordRequest, LoginRequest,
    OrderCreate, OrderUpdate, PredictRequest, ProductCreate, ProductUpdate,
    RegisterRequest, ResetPasswordRequest, StockAdjustRequest,
)
from security import (
    create_access_token, generate_otp_code, hash_password,
    logger, verify_access, verify_password,
)

app = FastAPI(title="Quản lý & Phân loại Đơn hàng (ASM 2)", version="2.1.0")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
Base.metadata.create_all(bind=engine)

DEFAULT_PRODUCTS = [
    ("SP001", "Màn hình 24 inch FullHD", "Màn hình", 2850000, 24, 10),
    ("SP002", "Switch Cisco 24 port", "Thiết bị mạng", 4600000, 6, 8),
    ("SP003", "Mực in HP chính hãng", "Văn phòng", 950000, 38, 15),
    ("SP004", "Laptop Dell Inspiron 15", "Máy tính", 15900000, 4, 8),
    ("SP005", "Chuột Logitech MX", "Phụ kiện", 1850000, 19, 10),
    ("SP006", "Tai nghe chống ồn", "Phụ kiện", 2150000, 12, 8),
    ("SP007", "Bàn phím cơ không dây", "Phụ kiện", 1450000, 0, 10),
    ("SP008", "Ổ cắm điện đa năng", "Văn phòng", 280000, 65, 20),
    ("SP009", "Bút trình chiếu laser", "Văn phòng", 350000, 28, 10),
    ("SP010", "Router Wifi 6", "Thiết bị mạng", 1650000, 7, 10),
    ("SP011", "Ổ cứng SSD 1TB NVMe", "Lưu trữ", 1950000, 15, 10),
    ("SP012", "Webcam FullHD họp online", "Phụ kiện", 890000, 22, 10),
    ("SP013", "Cáp HDMI 2m bọc dù", "Phụ kiện", 160000, 80, 20),
    ("SP014", "Loa hội nghị bluetooth", "Thiết bị họp", 2400000, 3, 6),
    ("SP015", "Máy in laser trắng đen", "Văn phòng", 3450000, 9, 6),
    ("SP016", "Hub chuyển đổi Type-C 7in1", "Phụ kiện", 690000, 0, 10),
    ("SP017", "Bộ lưu điện UPS 1000VA", "Thiết bị mạng", 2350000, 5, 8),
    ("SP018", "RAM DDR4 16GB", "Linh kiện", 1120000, 31, 12),
]

def _load_csv_to_db(db: Session, limit: int = 1230, reset: bool = False) -> int:
    csv_path = BASE_DIR / "orders_dataset.csv"
    if not csv_path.exists():
        return 0
    if reset:
        if engine.dialect.name == "postgresql":
            db.execute(text("TRUNCATE TABLE orders RESTART IDENTITY CASCADE"))
        else:
            db.query(Order).delete()
            try:
                db.execute(text("DELETE FROM sqlite_sequence WHERE name = 'orders'"))
            except Exception:
                pass
        db.commit()

    rng, now = random.Random(2026), datetime.now(timezone.utc)
    buckets = [(150, 180, 0.65), (120, 150, 1.05), (90, 120, 0.80), (60, 90, 1.40), (30, 60, 1.10), (1, 30, 1.85)]
    weights = [b[2] for b in buckets]
    orders = []
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if len(orders) >= limit:
                break
            d1, d2, _ = rng.choices(buckets, weights=weights, k=1)[0]
            cust = " ".join((row["customer_name"] or "").split())
            desc = " ".join((row["product_description"] or "").split())
            pri = (row["priority"] or "").strip().lower()
            st = (row["status"] or "").strip().capitalize()
            orders.append(Order(
                customer_name=cust if cust and cust.upper() != "N/A" else "Khách vãng lai (Thiếu tên)",
                product_description=desc if desc and desc not in {"...", "???"} else "(Mô tả trống)",
                priority="High" if pri in {"high", "h"} else "Low" if pri in {"low", "l"} else "Medium",
                status=st if st in {"Pending", "Processing", "Completed", "Cancelled"} else "Pending",
                created_at=now - timedelta(seconds=rng.randint(d1 * 86400, d2 * 86400)),
            ))
    db.bulk_save_objects(orders)
    db.commit()
    return len(orders)

def _build_priority_email(o: Order) -> EmailHistory:
    slug = "".join(c for c in strip_accents(o.customer_name).lower() if c.isalnum())[:16] or "khachhang"
    return EmailHistory(
        order_id=o.order_id,
        recipient_name=o.customer_name,
        recipient_email=f"{slug}@khachhang.vn",
        subject=f"[Ưu tiên High] Xác nhận xử lý gấp đơn hàng #{o.order_id}",
        body=(
            f"Kính gửi {o.customer_name},\n\n"
            f"Hệ thống đã tiếp nhận đơn hàng #{o.order_id} ở mức độ ưu tiên CAO (High).\n"
            f"Nội dung đơn: {o.product_description}\n"
            f"Trạng thái hiện tại: {o.status}\n\n"
            f"Bộ phận kho và giao vận đang ưu tiên đóng gói để giao sớm nhất trong ngày.\n"
            f"Trân trọng,\nBộ phận Quản lý Đơn hàng."
        ),
        status="Đã gửi",
    )

def _init_data():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.username == "admin").first():
            db.add(User(username="admin", email="admin@orderai.vn", full_name="Quản trị viên Hệ thống", password_hash=hash_password("admin123"), role="admin"))
            db.commit()
        if db.query(func.count(Order.order_id)).scalar() == 0:
            n = _load_csv_to_db(db, limit=1230, reset=False)
            if n:
                logger.info(f"Tự động nạp {n} đơn hàng mẫu từ CSV.")
        if db.query(func.count(Product.product_id)).scalar() == 0:
            db.bulk_save_objects([Product(sku=s, name=n, category=c, price=p, stock=st, min_stock=ms) for s, n, c, p, st, ms in DEFAULT_PRODUCTS])
            db.commit()
        if db.query(func.count(EmailHistory.email_id)).scalar() == 0:
            high_orders = db.query(Order).filter(Order.priority == "High").order_by(Order.created_at.desc()).limit(8).all()
            if high_orders:
                db.bulk_save_objects([_build_priority_email(o) for o in high_orders])
                db.commit()
    finally:
        db.close()

_init_data()
priority_model: OrderPriorityModel = load_or_train_model()
logger.info(f"Model 1 sẵn sàng - Accuracy: {priority_model.metrics.get('accuracy')}%")

def _find_user(db: Session, ident: str) -> Optional[User]:
    key = ident.strip().lower()
    return db.query(User).filter(or_(func.lower(User.username) == key, func.lower(User.email) == key)).first()

def _user_dict(u: User) -> Dict:
    return {"user_id": u.user_id, "username": u.username, "email": u.email, "full_name": u.full_name, "role": u.role}

def _order_dict(o: Order) -> Dict:
    return {"order_id": o.order_id, "customer_name": o.customer_name, "product_description": o.product_description, "priority": o.priority, "status": o.status, "created_at": o.created_at}

def _stock_state(stock: int, min_stock: int) -> str:
    return "Hết hàng" if stock <= 0 else "Sắp hết" if stock <= min_stock else "Còn hàng"

def _customer_group(name: str, count: int) -> str:
    low = strip_accents(name).lower()
    if "vip" in low or count >= 70:
        return "VIP"
    if any(k in low for k in ("cty", "cong ty", "shop", "cua hang", "phong kham")):
        return "Doanh nghiệp"
    return "Khách lẻ"

# 1. Trang chủ & Health Check
@app.get("/")
def home_page(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {
            "status": "ok", "database": "connected",
            "orders_count": db.query(func.count(Order.order_id)).scalar(),
            "products_count": db.query(func.count(Product.product_id)).scalar(),
            "users_count": db.query(func.count(User.user_id)).scalar(),
            "model_1": {"loaded": True, "algorithm": priority_model.algorithm, "accuracy": priority_model.metrics.get("accuracy")},
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Lỗi hệ thống: {e}")

# 2. Đăng ký, Đăng nhập & Quên mật khẩu
@app.post("/api/auth/register", status_code=201)
def register_user(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(or_(User.username == data.username, User.email == data.email)).first():
        raise HTTPException(status_code=400, detail="Tên đăng nhập hoặc email đã được sử dụng!")
    u = User(username=data.username, email=data.email, full_name=data.full_name, password_hash=hash_password(data.password), role="user")
    db.add(u)
    db.commit()
    db.refresh(u)
    token = create_access_token(u.user_id, u.username, u.email, u.full_name, u.role)
    return {"message": "Đăng ký tài khoản thành công!", "access_token": token, "token_type": "bearer", "user": _user_dict(u)}

@app.post("/api/auth/login")
def login_user(data: LoginRequest, db: Session = Depends(get_db)):
    u = _find_user(db, data.identifier)
    if not u or not verify_password(data.password, u.password_hash):
        raise HTTPException(status_code=401, detail="Tên đăng nhập/Email hoặc mật khẩu không đúng!")
    token = create_access_token(u.user_id, u.username, u.email, u.full_name, u.role)
    return {"message": "Đăng nhập thành công!", "access_token": token, "token_type": "bearer", "user": _user_dict(u)}

@app.get("/api/auth/me")
def get_current_user(auth: Dict = Depends(verify_access)):
    return {"user": auth}

@app.post("/api/auth/forgot-password")
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    u = _find_user(db, data.identifier)
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản khớp với tên đăng nhập hoặc email!")
    otp = generate_otp_code()
    u.reset_code = otp
    u.reset_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    db.commit()
    return {"message": f"Mã OTP đã được tạo cho {u.email} (hiệu lực 10 phút).", "email": u.email, "expires_in_minutes": 10, "demo_otp": otp}

@app.post("/api/auth/reset-password")
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)):
    u = _find_user(db, data.identifier)
    if not u or not u.reset_code:
        raise HTTPException(status_code=400, detail="Chưa có yêu cầu đặt lại mật khẩu hợp lệ!")
    if u.reset_code != data.otp_code.strip():
        raise HTTPException(status_code=400, detail="Mã OTP không chính xác!")
    exp = u.reset_expires_at
    if exp and datetime.now(timezone.utc) > (exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp):
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn!")
    u.password_hash, u.reset_code, u.reset_expires_at = hash_password(data.new_password), None, None
    db.commit()
    return {"message": "Đổi mật khẩu thành công! Bạn có thể đăng nhập bằng mật khẩu mới."}

# 3. Tổng quan & Thống kê Biểu đồ
@app.get("/api/orders/stats")
def get_order_stats(db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    total = db.query(func.count(Order.order_id)).scalar() or 0
    by_pri = {"High": 0, "Medium": 0, "Low": 0}
    for k, c in db.query(Order.priority, func.count(Order.order_id)).group_by(Order.priority).all():
        if k in by_pri:
            by_pri[k] = c
    by_st = {"Pending": 0, "Processing": 0, "Completed": 0, "Cancelled": 0}
    for k, c in db.query(Order.status, func.count(Order.order_id)).group_by(Order.status).all():
        if k in by_st:
            by_st[k] = c

    monthly = defaultdict(lambda: {"total": 0, "High": 0, "Medium": 0, "Low": 0})
    for dt, pri in db.query(Order.created_at, Order.priority).all():
        if dt:
            m = dt.strftime("%Y-%m")
            monthly[m]["total"] += 1
            if pri in by_pri:
                monthly[m][pri] += 1

    top_cust = [
        {"customer_name": name, "count": cnt}
        for name, cnt in db.query(Order.customer_name, func.count(Order.order_id))
        .group_by(Order.customer_name).order_by(func.count(Order.order_id).desc()).limit(5).all()
    ]
    return {
        "total_orders": total, "by_priority": by_pri, "by_status": by_st,
        "completion_rate": round(by_st["Completed"] / total * 100, 1) if total else 0.0,
        "high_priority_rate": round(by_pri["High"] / total * 100, 1) if total else 0.0,
        "monthly_trend": [{"month": m, **monthly[m]} for m in sorted(monthly)],
        "top_customers": top_cust,
    }

# 4. Quản lý Đơn hàng (Lọc, CRUD & Nạp CSV)
@app.get("/api/orders")
def get_orders(
    priority: Optional[str] = None, status: Optional[str] = None, search: Optional[str] = None,
    date_from: Optional[str] = None, date_to: Optional[str] = None,
    sort: str = "id_asc", skip: int = 0, limit: int = 20,
    db: Session = Depends(get_db), _: Dict = Depends(verify_access),
):
    q = db.query(Order)
    if priority:
        q = q.filter(Order.priority == priority)
    if status:
        q = q.filter(Order.status == status)
    if search and search.strip():
        kw = search.strip()
        conds = [Order.customer_name.ilike(f"%{kw}%"), Order.product_description.ilike(f"%{kw}%")]
        if kw.isdigit():
            conds.append(Order.order_id == int(kw))
        q = q.filter(or_(*conds))
    for val, op in ((date_from, "from"), (date_to, "to")):
        if val:
            try:
                dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                q = q.filter(Order.created_at >= dt) if op == "from" else q.filter(Order.created_at < dt + timedelta(days=1))
            except ValueError:
                pass
    sorts = {
        "id_asc": Order.order_id.asc(), "id_desc": Order.order_id.desc(),
        "name_asc": func.lower(Order.customer_name).asc(), "name_desc": func.lower(Order.customer_name).desc(),
        "date_desc": Order.created_at.desc(), "date_asc": Order.created_at.asc(),
    }
    return {"total": q.count(), "items": q.order_by(sorts.get(sort, Order.order_id.asc()), Order.order_id.asc()).offset(skip).limit(limit).all()}

@app.get("/api/orders/{order_id}")
def get_order_by_id(order_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = db.query(Order).filter(Order.order_id == order_id).first()
    if not o:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    return {**_order_dict(o), "ml_analysis": priority_model.predict(o.product_description, o.customer_name)}

@app.post("/api/orders", status_code=201)
def create_order(data: OrderCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    ml_res = priority_model.predict(data.product_description, data.customer_name) if (data.auto_predict or data.priority is None) else None
    o = Order(
        customer_name=data.customer_name, product_description=data.product_description,
        priority=ml_res["predicted_priority"] if ml_res else data.priority.value, status=data.status.value,
    )
    db.add(o)
    db.commit()
    db.refresh(o)
    if o.priority == "High":
        db.add(_build_priority_email(o))
        db.commit()
    return {**_order_dict(o), "ml_prediction": ml_res}

@app.put("/api/orders/{order_id}")
def update_order(order_id: int, data: OrderUpdate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = db.query(Order).filter(Order.order_id == order_id).first()
    if not o:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    for field, val in data.model_dump(exclude_none=True).items():
        setattr(o, field, val.value if hasattr(val, "value") else val)
    db.commit()
    db.refresh(o)
    return o

@app.delete("/api/orders/{order_id}")
def delete_order(order_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = db.query(Order).filter(Order.order_id == order_id).first()
    if not o:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
    db.delete(o)
    db.commit()
    return {"message": f"Xóa đơn hàng #{order_id} thành công!"}

@app.post("/api/orders/seed")
def seed_orders(limit: int = 1230, reset: bool = True, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    if not (BASE_DIR / "orders_dataset.csv").exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy orders_dataset.csv")
    return {"message": f"Đã nạp thành công {_load_csv_to_db(db, limit=limit, reset=reset)} đơn hàng!"}

# 5. Khách hàng (tổng hợp trực tiếp từ bảng orders)
@app.get("/api/customers")
def get_customers(search: Optional[str] = None, group: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    agg: Dict[str, Dict] = {}
    for name, pri, st, dt in db.query(Order.customer_name, Order.priority, Order.status, Order.created_at).all():
        rec = agg.setdefault(name, {"customer_name": name, "total_orders": 0, "high_orders": 0, "completed_orders": 0, "pending_orders": 0, "last_order_at": None})
        rec["total_orders"] += 1
        rec["high_orders"] += int(pri == "High")
        rec["completed_orders"] += int(st == "Completed")
        rec["pending_orders"] += int(st in ("Pending", "Processing"))
        if dt and (rec["last_order_at"] is None or dt > rec["last_order_at"]):
            rec["last_order_at"] = dt

    items = []
    kw = (search or "").strip().lower()
    for rec in agg.values():
        rec["group"] = _customer_group(rec["customer_name"], rec["total_orders"])
        if kw and kw not in rec["customer_name"].lower():
            continue
        if group and rec["group"] != group:
            continue
        items.append(rec)

    items.sort(key=lambda x: x["total_orders"], reverse=True)
    return {
        "total": len(items),
        "vip_count": sum(1 for x in items if x["group"] == "VIP"),
        "b2b_count": sum(1 for x in items if x["group"] == "Doanh nghiệp"),
        "items": items,
    }

# 6. Sản phẩm & Kho hàng
@app.get("/api/products")
def get_products(search: Optional[str] = None, category: Optional[str] = None, stock_status: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    descs = [strip_accents(d or "").lower() for (d,) in db.query(Order.product_description).all()]
    prods = db.query(Product).order_by(Product.product_id.asc()).all()
    all_cats = sorted({p.category for p in prods})

    kw = strip_accents(search or "").strip().lower()
    items = []
    total_stock, low_cnt, out_cnt, total_val = 0, 0, 0, 0
    for p in prods:
        state = _stock_state(p.stock, p.min_stock)
        total_stock += p.stock
        total_val += p.stock * p.price
        low_cnt += int(state == "Sắp hết")
        out_cnt += int(state == "Hết hàng")

        p_key = strip_accents(p.name).lower()
        if kw and kw not in p_key and kw not in p.sku.lower():
            continue
        if category and p.category != category:
            continue
        if stock_status and state != stock_status:
            continue

        order_hits = sum(1 for d in descs if p_key in d)
        items.append({
            "product_id": p.product_id, "sku": p.sku, "name": p.name, "category": p.category,
            "price": p.price, "stock": p.stock, "min_stock": p.min_stock,
            "stock_status": state, "order_count": order_hits, "updated_at": p.updated_at,
        })

    return {
        "total": len(items), "categories": all_cats,
        "summary": {"total_sku": len(prods), "total_stock": total_stock, "low_stock": low_cnt, "out_stock": out_cnt, "inventory_value": total_val},
        "items": items,
    }

@app.post("/api/products", status_code=201)
def create_product(data: ProductCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    if db.query(Product).filter(func.lower(Product.sku) == data.sku.lower()).first():
        raise HTTPException(status_code=400, detail="Mã sản phẩm (SKU) đã tồn tại!")
    p = Product(sku=data.sku.upper(), name=data.name, category=data.category, price=data.price, stock=data.stock, min_stock=data.min_stock)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p

@app.put("/api/products/{product_id}")
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = db.query(Product).filter(Product.product_id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return p

@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = db.query(Product).filter(Product.product_id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    db.delete(p)
    db.commit()
    return {"message": f"Đã xóa sản phẩm {p.sku}!"}

@app.post("/api/products/{product_id}/stock")
def adjust_stock(product_id: int, data: StockAdjustRequest, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = db.query(Product).filter(Product.product_id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    new_stock = p.stock + data.delta
    if new_stock < 0:
        raise HTTPException(status_code=400, detail=f"Không thể xuất quá tồn kho hiện tại ({p.stock})!")
    p.stock = new_stock
    db.commit()
    db.refresh(p)
    return {"product_id": p.product_id, "sku": p.sku, "stock": p.stock, "stock_status": _stock_state(p.stock, p.min_stock)}

# 7. Trợ lý kinh doanh (phân tích trực tiếp trên dữ liệu thật trong PostgreSQL)
@app.post("/api/assistant/ask")
def ask_business_assistant(req: AssistantRequest, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    q = strip_accents(req.question).lower()
    total_orders = db.query(func.count(Order.order_id)).scalar() or 0
    high_open = db.query(Order).filter(Order.priority == "High", Order.status.in_(["Pending", "Processing"])).order_by(Order.created_at.desc()).all()
    prods = db.query(Product).all()
    out_prods = [p for p in prods if p.stock <= 0]
    low_prods = [p for p in prods if 0 < p.stock <= p.min_stock]

    if any(k in q for k in ("kho", "ton kho", "het hang", "sap het", "nhap hang")):
        lines = [f"Tình trạng kho hàng hiện tại ({len(prods)} mã sản phẩm):"]
        if out_prods:
            lines.append("- Đã hết hàng (0 cái): " + ", ".join(f"{p.name} ({p.sku})" for p in out_prods))
        if low_prods:
            lines.append("- Sắp hết hàng (<= định mức): " + ", ".join(f"{p.name} (còn {p.stock}/{p.min_stock})" for p in low_prods))
        if not out_prods and not low_prods:
            lines.append("- Tất cả sản phẩm đều đang đủ tồn kho an toàn.")
        lines.append("Gợi ý: Nên ưu tiên nhập bổ sung nhóm sản phẩm hết hàng và sắp hết ở mục Kho hàng.")
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("gap", "high", "uu tien", "cho xu ly")):
        lines = [f"Hiện có {len(high_open)} đơn ưu tiên High đang ở trạng thái Pending/Processing."]
        for o in high_open[:5]:
            lines.append(f"- Đơn #{o.order_id} | {o.customer_name} ({o.status}): {o.product_description[:75]}")
        lines.append("Gợi ý: Tập trung xử lý dứt điểm các đơn High đang Pending trước để đảm bảo SLA trong ngày.")
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("khach", "vip", "top")):
        top5 = db.query(Order.customer_name, func.count(Order.order_id)).group_by(Order.customer_name).order_by(func.count(Order.order_id).desc()).limit(5).all()
        lines = ["Top 5 khách hàng đặt nhiều đơn nhất:"]
        for i, (name, cnt) in enumerate(top5, 1):
            lines.append(f"{i}. {name}: {cnt} đơn")
        lines.append("Gợi ý: Nhóm khách này chiếm tỷ trọng lớn, nên gắn chính sách chăm sóc VIP và giao ưu tiên.")
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("san pham", "ban chay", "doanh thu")):
        descs = [strip_accents(d or "").lower() for (d,) in db.query(Order.product_description).all()]
        ranked = sorted(((p, sum(1 for d in descs if strip_accents(p.name).lower() in d)) for p in prods), key=lambda x: x[1], reverse=True)[:5]
        lines = ["Top 5 sản phẩm xuất hiện nhiều trong đơn hàng:"]
        for i, (p, cnt) in enumerate(ranked, 1):
            lines.append(f"{i}. {p.name} ({p.sku}): {cnt} đơn | Giá {p.price:,} đ | Tồn kho: {p.stock}")
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("mo hinh", "model", "ml", "chinh xac", "f1", "accuracy")):
        m = priority_model.metrics
        return {"answer": f"Model 1 ({m['algorithm']}) hiện đạt Accuracy {m['accuracy']}% và Macro F1 {m['macro_f1']}% trên {m['test_size']} mẫu kiểm thử (tổng {m['total_samples']} mẫu hợp lệ). Bạn có thể xem chi tiết Confusion Matrix ở mục Đánh giá mô hình."}

    # Mặc định: báo cáo tóm tắt tổng quan + gợi ý vận hành
    completed = db.query(func.count(Order.order_id)).filter(Order.status == "Completed").scalar() or 0
    rate = round(completed / total_orders * 100, 1) if total_orders else 0
    inv_val = sum(p.stock * p.price for p in prods)
    return {
        "answer": (
            f"Tóm tắt tình hình kinh doanh hiện tại:\n"
            f"- Tổng đơn hàng: {total_orders:,} đơn (hoàn thành {rate}%).\n"
            f"- Đơn High cần xử lý ngay: {len(high_open)} đơn.\n"
            f"- Kho hàng: {len(out_prods)} mã hết hàng, {len(low_prods)} mã sắp hết (tổng giá trị tồn: {inv_val:,} đ).\n"
            f"- Bạn có thể hỏi cụ thể hơn về: đơn gấp High, tồn kho sắp hết, top khách hàng VIP, sản phẩm bán chạy, hoặc đánh giá mô hình ML."
        )
    }

# 8. Model 1 - Dự đoán, Đánh giá & Huấn luyện lại
@app.post("/api/ml/predict")
def predict_order_priority(req: PredictRequest, _: Dict = Depends(verify_access)):
    return priority_model.predict(req.product_description, req.customer_name or "")

@app.get("/api/ml/evaluation")
def get_model_evaluation(_: Dict = Depends(verify_access)):
    return priority_model.metrics

@app.post("/api/ml/retrain")
def retrain_model(source: str = "database", db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    global priority_model
    samples, src_name = None, "orders_dataset.csv"
    if source == "database":
        rows = [(d.strip(), (c or "").strip(), p) for d, c, p in db.query(Order.product_description, Order.customer_name, Order.priority).all() if d and p in LABELS]
        if len(rows) >= 30:
            samples, src_name = rows, "Database hiện tại"
    priority_model = train_and_save_model(samples=samples, source_name=src_name)
    return {"message": "Đã huấn luyện lại Model 1 thành công!", "metrics": priority_model.metrics}

# 9. Lịch sử email
@app.get("/api/emails")
def get_emails(search: Optional[str] = None, status: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    q = db.query(EmailHistory)
    if status:
        q = q.filter(EmailHistory.status == status)
    if search and search.strip():
        kw = search.strip()
        q = q.filter(or_(
            EmailHistory.recipient_name.ilike(f"%{kw}%"),
            EmailHistory.recipient_email.ilike(f"%{kw}%"),
            EmailHistory.subject.ilike(f"%{kw}%"),
        ))
    items = q.order_by(EmailHistory.email_id.desc()).limit(100).all()
    return {"total": len(items), "items": items}

@app.post("/api/emails", status_code=201)
def create_email(data: EmailCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    e = EmailHistory(
        order_id=data.order_id, recipient_name=data.recipient_name.strip(),
        recipient_email=data.recipient_email.strip(), subject=data.subject.strip(),
        body=data.body.strip(), status=data.status.strip() or "Đã gửi",
    )
    db.add(e)
    db.commit()
    db.refresh(e)
    return e

@app.delete("/api/emails/{email_id}")
def delete_email(email_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    e = db.query(EmailHistory).filter(EmailHistory.email_id == email_id).first()
    if not e:
        raise HTTPException(status_code=404, detail="Không tìm thấy email")
    db.delete(e)
    db.commit()
    return {"message": f"Đã xóa email #{email_id}!"}
