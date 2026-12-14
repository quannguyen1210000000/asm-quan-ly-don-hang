# main.py - FastAPI Backend (ASM 2: Auth, 9 chức năng quản lý & Model 1 ML)
import csv, random, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine, get_db
from mailer import send_real_email
from ml_model import LABELS, OrderPriorityModel, load_or_train_model, strip_accents, train_and_save_model
from models import EmailHistory, Order, Product, User
from schemas import (
    AssistantRequest, EmailCreate, ForgotPasswordRequest, LoginRequest,
    OrderCreate, OrderUpdate, PredictRequest, ProductCreate, ProductUpdate,
    RegisterRequest, ResetPasswordRequest, StockAdjustRequest,
)
from security import create_access_token, generate_otp_code, hash_password, logger, verify_access, verify_password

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

# --- Hàm hỗ trợ chung ---
def get_or_404(db: Session, model, col, val, msg="Không tìm thấy dữ liệu"):
    obj = db.query(model).filter(col == val).first()
    if not obj:
        raise HTTPException(status_code=404, detail=msg)
    return obj

def find_user(db: Session, ident: str) -> Optional[User]:
    k = ident.strip().lower()
    return db.query(User).filter(or_(func.lower(User.username) == k, func.lower(User.email) == k)).first()

def auth_response(u: User, msg: str) -> Dict:
    token = create_access_token(u.user_id, u.username, u.email, u.full_name, u.role)
    user_info = {"user_id": u.user_id, "username": u.username, "email": u.email, "full_name": u.full_name, "role": u.role}
    return {"message": msg, "access_token": token, "token_type": "bearer", "user": user_info}

def order_dict(o: Order) -> Dict:
    return {"order_id": o.order_id, "customer_name": o.customer_name, "product_description": o.product_description, "priority": o.priority, "status": o.status, "created_at": o.created_at}

def stock_state(stock: int, min_stock: int) -> str:
    return "Hết hàng" if stock <= 0 else "Sắp hết" if stock <= min_stock else "Còn hàng"

def customer_group(name: str, count: int) -> str:
    low = strip_accents(name).lower()
    if "vip" in low or count >= 70:
        return "VIP"
    if any(k in low for k in ("cty", "cong ty", "shop", "cua hang", "phong kham")):
        return "Doanh nghiệp"
    return "Khách lẻ"

def build_priority_email(o: Order) -> EmailHistory:
    slug = "".join(c for c in strip_accents(o.customer_name).lower() if c.isalnum())[:16] or "khachhang"
    body = f"Kính gửi {o.customer_name},\n\nĐơn hàng #{o.order_id} đã được tiếp nhận ở mức ưu tiên High.\nNội dung: {o.product_description}\nTrạng thái: {o.status}\n\nBộ phận kho đang ưu tiên giao sớm trong ngày.\nTrân trọng."
    return EmailHistory(order_id=o.order_id, recipient_name=o.customer_name, recipient_email=f"{slug}@khachhang.vn", subject=f"[Ưu tiên High] Xác nhận đơn hàng #{o.order_id}", body=body, status="Đã gửi")

def load_csv_to_db(db: Session, limit: int = 1230, reset: bool = False) -> int:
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
            pri, st = (row["priority"] or "").strip().lower(), (row["status"] or "").strip().capitalize()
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

def init_data():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.username == "admin").first():
            db.add(User(username="admin", email="admin@orderai.vn", full_name="Quản trị viên Hệ thống", password_hash=hash_password("admin123"), role="admin"))
            db.commit()
        if db.query(func.count(Order.order_id)).scalar() == 0:
            load_csv_to_db(db, limit=1230, reset=False)
        if db.query(func.count(Product.product_id)).scalar() == 0:
            db.bulk_save_objects([Product(sku=s, name=n, category=c, price=p, stock=st, min_stock=ms) for s, n, c, p, st, ms in DEFAULT_PRODUCTS])
            db.commit()
        if db.query(func.count(EmailHistory.email_id)).scalar() == 0:
            highs = db.query(Order).filter(Order.priority == "High").order_by(Order.created_at.desc()).limit(8).all()
            if highs:
                db.bulk_save_objects([build_priority_email(o) for o in highs])
                db.commit()
    finally:
        db.close()

init_data()
priority_model: OrderPriorityModel = load_or_train_model()
logger.info(f"Model 1 sẵn sàng - Accuracy: {priority_model.metrics.get('accuracy')}%")

# --- 1. Trang chủ & Health ---
@app.get("/")
def home_page(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok", "database": "connected",
        "orders_count": db.query(func.count(Order.order_id)).scalar(),
        "products_count": db.query(func.count(Product.product_id)).scalar(),
        "users_count": db.query(func.count(User.user_id)).scalar(),
        "model_1": {"loaded": True, "algorithm": priority_model.algorithm, "accuracy": priority_model.metrics.get("accuracy")},
    }

# --- 2. Đăng nhập, Đăng ký & Quên mật khẩu ---
@app.post("/api/auth/register", status_code=201)
def register_user(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(or_(User.username == data.username, User.email == data.email)).first():
        raise HTTPException(status_code=400, detail="Tên đăng nhập hoặc email đã tồn tại!")
    u = User(username=data.username, email=data.email, full_name=data.full_name.strip(), password_hash=hash_password(data.password))
    db.add(u)
    db.commit()
    db.refresh(u)
    return auth_response(u, "Đăng ký tài khoản thành công!")

@app.post("/api/auth/login")
def login_user(data: LoginRequest, db: Session = Depends(get_db)):
    u = find_user(db, data.identifier)
    if not u or not verify_password(data.password, u.password_hash):
        raise HTTPException(status_code=401, detail="Tài khoản hoặc mật khẩu không đúng!")
    return auth_response(u, "Đăng nhập thành công!")

@app.get("/api/auth/me")
def get_current_user(auth: Dict = Depends(verify_access)):
    return {"user": auth}

@app.post("/api/auth/forgot-password")
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    u = find_user(db, data.identifier)
    if not u:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản này!")
    otp = generate_otp_code()
    u.reset_code, u.reset_expires_at = otp, datetime.now(timezone.utc) + timedelta(minutes=10)
    db.commit()
    subject = "[Order Management] Mã OTP khôi phục mật khẩu"
    body = f"Xin chào {u.full_name},\n\nMã OTP đặt lại mật khẩu của bạn là: {otp}\nMã có hiệu lực trong 10 phút.\n\nNếu bạn không yêu cầu, vui lòng bỏ qua email này."
    sent, info = send_real_email(u.email, subject, body)
    db.add(EmailHistory(recipient_name=u.full_name, recipient_email=u.email, subject=subject, body=body, status="Đã gửi" if sent else "Lưu mẫu"))
    db.commit()
    if sent:
        return {"message": f"Đã gửi mã OTP tới hộp thư {u.email} (hiệu lực 10 phút).", "email": u.email, "sent": True}
    return {"message": f"Đã tạo mã OTP cho {u.email} ({info}).", "email": u.email, "sent": False, "demo_otp": otp}

@app.post("/api/auth/reset-password")
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)):
    u = find_user(db, data.identifier)
    if not u or u.reset_code != data.otp_code.strip():
        raise HTTPException(status_code=400, detail="Mã OTP không hợp lệ!")
    exp = u.reset_expires_at
    if exp and datetime.now(timezone.utc) > (exp.replace(tzinfo=timezone.utc) if exp.tzinfo is None else exp):
        raise HTTPException(status_code=400, detail="Mã OTP đã hết hạn!")
    u.password_hash, u.reset_code, u.reset_expires_at = hash_password(data.new_password), None, None
    db.commit()
    return {"message": "Đổi mật khẩu thành công!"}

# --- 3. Tổng quan & Biểu đồ ---
@app.get("/api/orders/stats")
def get_order_stats(db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    total = db.query(func.count(Order.order_id)).scalar() or 0
    by_pri = {"High": 0, "Medium": 0, "Low": 0}
    by_st = {"Pending": 0, "Processing": 0, "Completed": 0, "Cancelled": 0}
    for k, c in db.query(Order.priority, func.count(Order.order_id)).group_by(Order.priority).all():
        if k in by_pri:
            by_pri[k] = c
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

    top5 = db.query(Order.customer_name, func.count(Order.order_id)).group_by(Order.customer_name).order_by(func.count(Order.order_id).desc()).limit(5).all()
    return {
        "total_orders": total, "by_priority": by_pri, "by_status": by_st,
        "completion_rate": round(by_st["Completed"] / total * 100, 1) if total else 0.0,
        "high_priority_rate": round(by_pri["High"] / total * 100, 1) if total else 0.0,
        "monthly_trend": [{"month": m, **monthly[m]} for m in sorted(monthly)],
        "top_customers": [{"customer_name": n, "count": c} for n, c in top5],
    }

# --- 4. Đơn hàng (CRUD, lọc & nạp CSV) ---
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
    for val, is_from in ((date_from, True), (date_to, False)):
        if val:
            try:
                dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                q = q.filter(Order.created_at >= dt) if is_from else q.filter(Order.created_at < dt + timedelta(days=1))
            except ValueError:
                pass
    sorts = {"id_asc": Order.order_id.asc(), "id_desc": Order.order_id.desc(), "name_asc": func.lower(Order.customer_name).asc(), "name_desc": func.lower(Order.customer_name).desc(), "date_desc": Order.created_at.desc(), "date_asc": Order.created_at.asc()}
    return {"total": q.count(), "items": q.order_by(sorts.get(sort, Order.order_id.asc()), Order.order_id.asc()).offset(skip).limit(limit).all()}

@app.get("/api/orders/{order_id}")
def get_order_by_id(order_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = get_or_404(db, Order, Order.order_id, order_id, "Không tìm thấy đơn hàng")
    return {**order_dict(o), "ml_analysis": priority_model.predict(o.product_description, o.customer_name)}

@app.post("/api/orders", status_code=201)
def create_order(data: OrderCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    ml = priority_model.predict(data.product_description, data.customer_name) if (data.auto_predict or data.priority is None) else None
    o = Order(customer_name=data.customer_name, product_description=data.product_description, priority=ml["predicted_priority"] if ml else data.priority.value, status=data.status.value)
    db.add(o)
    db.commit()
    db.refresh(o)
    if o.priority == "High":
        db.add(build_priority_email(o))
        db.commit()
    return {**order_dict(o), "ml_prediction": ml}

@app.put("/api/orders/{order_id}")
def update_order(order_id: int, data: OrderUpdate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = get_or_404(db, Order, Order.order_id, order_id, "Không tìm thấy đơn hàng")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(o, k, v.value if hasattr(v, "value") else (v.strip() if isinstance(v, str) else v))
    db.commit()
    db.refresh(o)
    return o

@app.delete("/api/orders/{order_id}")
def delete_order(order_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    o = get_or_404(db, Order, Order.order_id, order_id, "Không tìm thấy đơn hàng")
    db.delete(o)
    db.commit()
    return {"message": f"Đã xóa đơn #{order_id}!"}

@app.post("/api/orders/seed")
def seed_orders(limit: int = 1230, reset: bool = True, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    if not (BASE_DIR / "orders_dataset.csv").exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy orders_dataset.csv")
    return {"message": f"Đã nạp {load_csv_to_db(db, limit=limit, reset=reset)} đơn hàng!"}

# --- 5. Khách hàng ---
@app.get("/api/customers")
def get_customers(search: Optional[str] = None, group: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    agg = {}
    for name, pri, st, dt in db.query(Order.customer_name, Order.priority, Order.status, Order.created_at).all():
        r = agg.setdefault(name, {"customer_name": name, "total_orders": 0, "high_orders": 0, "completed_orders": 0, "pending_orders": 0, "last_order_at": None})
        r["total_orders"] += 1
        r["high_orders"] += int(pri == "High")
        r["completed_orders"] += int(st == "Completed")
        r["pending_orders"] += int(st in ("Pending", "Processing"))
        if dt and (r["last_order_at"] is None or dt > r["last_order_at"]):
            r["last_order_at"] = dt

    kw = (search or "").strip().lower()
    items = []
    for r in agg.values():
        r["group"] = customer_group(r["customer_name"], r["total_orders"])
        if (not kw or kw in r["customer_name"].lower()) and (not group or r["group"] == group):
            items.append(r)
    items.sort(key=lambda x: x["total_orders"], reverse=True)
    return {"total": len(items), "vip_count": sum(x["group"] == "VIP" for x in items), "b2b_count": sum(x["group"] == "Doanh nghiệp" for x in items), "items": items}

# --- 6. Sản phẩm & Kho hàng ---
@app.get("/api/products")
def get_products(search: Optional[str] = None, category: Optional[str] = None, stock_status: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    descs = [strip_accents(d or "").lower() for (d,) in db.query(Order.product_description).all()]
    prods = db.query(Product).order_by(Product.product_id.asc()).all()
    kw = strip_accents(search or "").strip().lower()
    items, total_stock, low_cnt, out_cnt, total_val = [], 0, 0, 0, 0

    for p in prods:
        st = stock_state(p.stock, p.min_stock)
        total_stock += p.stock
        total_val += p.stock * p.price
        low_cnt += int(st == "Sắp hết")
        out_cnt += int(st == "Hết hàng")
        key = strip_accents(p.name).lower()
        if (kw and kw not in key and kw not in p.sku.lower()) or (category and p.category != category) or (stock_status and st != stock_status):
            continue
        items.append({"product_id": p.product_id, "sku": p.sku, "name": p.name, "category": p.category, "price": p.price, "stock": p.stock, "min_stock": p.min_stock, "stock_status": st, "order_count": sum(key in d for d in descs)})

    return {"total": len(items), "categories": sorted({p.category for p in prods}), "summary": {"total_sku": len(prods), "total_stock": total_stock, "low_stock": low_cnt, "out_stock": out_cnt, "inventory_value": total_val}, "items": items}

@app.post("/api/products", status_code=201)
def create_product(data: ProductCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    if db.query(Product).filter(func.lower(Product.sku) == data.sku.strip().lower()).first():
        raise HTTPException(status_code=400, detail="Mã SKU đã tồn tại!")
    p = Product(sku=data.sku.strip().upper(), name=data.name.strip(), category=data.category.strip(), price=data.price, stock=data.stock, min_stock=data.min_stock)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p

@app.put("/api/products/{product_id}")
def update_product(product_id: int, data: ProductUpdate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = get_or_404(db, Product, Product.product_id, product_id, "Không tìm thấy sản phẩm")
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(p, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    db.refresh(p)
    return p

@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = get_or_404(db, Product, Product.product_id, product_id, "Không tìm thấy sản phẩm")
    db.delete(p)
    db.commit()
    return {"message": f"Đã xóa sản phẩm {p.sku}!"}

@app.post("/api/products/{product_id}/stock")
def adjust_stock(product_id: int, data: StockAdjustRequest, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    p = get_or_404(db, Product, Product.product_id, product_id, "Không tìm thấy sản phẩm")
    if p.stock + data.delta < 0:
        raise HTTPException(status_code=400, detail=f"Không thể xuất quá tồn kho ({p.stock})!")
    p.stock += data.delta
    db.commit()
    return {"product_id": p.product_id, "sku": p.sku, "stock": p.stock, "stock_status": stock_state(p.stock, p.min_stock)}

# --- 7. Trợ lý kinh doanh ---
@app.post("/api/assistant/ask")
def ask_business_assistant(req: AssistantRequest, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    q = strip_accents(req.question).lower()
    total = db.query(func.count(Order.order_id)).scalar() or 0
    high_open = db.query(Order).filter(Order.priority == "High", Order.status.in_(["Pending", "Processing"])).order_by(Order.created_at.desc()).all()
    prods = db.query(Product).all()
    out_p, low_p = [p for p in prods if p.stock <= 0], [p for p in prods if 0 < p.stock <= p.min_stock]

    if any(k in q for k in ("kho", "ton kho", "het hang", "sap het", "nhap")):
        lines = [f"Kho hàng ({len(prods)} mã):"]
        if out_p:
            lines.append("- Hết hàng: " + ", ".join(f"{p.name} ({p.sku})" for p in out_p))
        if low_p:
            lines.append("- Sắp hết: " + ", ".join(f"{p.name} (còn {p.stock}/{p.min_stock})" for p in low_p))
        lines.append("Gợi ý: Nhập bổ sung các mã trên ở mục Kho hàng.")
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("gap", "high", "uu tien", "cho xu ly")):
        lines = [f"Có {len(high_open)} đơn High đang chờ/xử lý:"]
        lines += [f"- Đơn #{o.order_id} | {o.customer_name} ({o.status}): {o.product_description[:70]}" for o in high_open[:5]]
        return {"answer": "\n".join(lines)}

    if any(k in q for k in ("khach", "vip", "top")):
        top5 = db.query(Order.customer_name, func.count(Order.order_id)).group_by(Order.customer_name).order_by(func.count(Order.order_id).desc()).limit(5).all()
        return {"answer": "Top 5 khách đặt nhiều nhất:\n" + "\n".join(f"{i}. {n}: {c} đơn" for i, (n, c) in enumerate(top5, 1))}

    if any(k in q for k in ("san pham", "ban chay")):
        descs = [strip_accents(d or "").lower() for (d,) in db.query(Order.product_description).all()]
        top5 = sorted(((p, sum(strip_accents(p.name).lower() in d for d in descs)) for p in prods), key=lambda x: x[1], reverse=True)[:5]
        return {"answer": "Top 5 sản phẩm nổi bật:\n" + "\n".join(f"{i}. {p.name} ({p.sku}): {c} đơn | Tồn {p.stock}" for i, (p, c) in enumerate(top5, 1))}

    if any(k in q for k in ("mo hinh", "model", "ml", "chinh xac", "f1", "accuracy")):
        m = priority_model.metrics
        return {"answer": f"Model 1 ({m['algorithm']}) đạt Accuracy {m['accuracy']}% và Macro F1 {m['macro_f1']}% trên {m['test_size']} mẫu kiểm thử."}

    done = db.query(func.count(Order.order_id)).filter(Order.status == "Completed").scalar() or 0
    val = sum(p.stock * p.price for p in prods)
    return {"answer": f"Tổng quan hiện tại:\n- Tổng đơn: {total:,} (hoàn thành {round(done / total * 100, 1) if total else 0}%)\n- Đơn High đang mở: {len(high_open)}\n- Kho: {len(out_p)} hết hàng, {len(low_p)} sắp hết (giá trị tồn {val:,} đ)"}

# --- 8. Model 1: Dự đoán & Đánh giá ---
@app.post("/api/ml/predict")
def predict_order_priority(req: PredictRequest, _: Dict = Depends(verify_access)):
    return priority_model.predict(req.product_description, req.customer_name or "")

@app.get("/api/ml/evaluation")
def get_model_evaluation(_: Dict = Depends(verify_access)):
    return priority_model.metrics

@app.post("/api/ml/retrain")
def retrain_model(source: str = "database", db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    global priority_model
    samples, src = None, "orders_dataset.csv"
    if source == "database":
        rows = [(d.strip(), (c or "").strip(), p) for d, c, p in db.query(Order.product_description, Order.customer_name, Order.priority).all() if d and p in LABELS]
        if len(rows) >= 30:
            samples, src = rows, "Database hiện tại"
    priority_model = train_and_save_model(samples=samples, source_name=src)
    return {"message": "Đã huấn luyện lại Model 1!", "metrics": priority_model.metrics}

# --- 9. Lịch sử email ---
@app.get("/api/emails")
def get_emails(search: Optional[str] = None, status: Optional[str] = None, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    q = db.query(EmailHistory)
    if status:
        q = q.filter(EmailHistory.status == status)
    if search and search.strip():
        kw = search.strip()
        q = q.filter(or_(EmailHistory.recipient_name.ilike(f"%{kw}%"), EmailHistory.recipient_email.ilike(f"%{kw}%"), EmailHistory.subject.ilike(f"%{kw}%")))
    items = q.order_by(EmailHistory.email_id.desc()).limit(100).all()
    return {"total": len(items), "items": items}

@app.post("/api/emails", status_code=201)
def create_email(data: EmailCreate, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    want_send = (data.status.strip() or "Đã gửi") == "Đã gửi"
    final_status, note = data.status.strip() or "Đã gửi", "Đã lưu bản nháp."
    if want_send:
        sent, info = send_real_email(data.recipient_email.strip(), data.subject.strip(), data.body.strip())
        final_status = "Đã gửi" if sent else ("Lưu mẫu" if "Chưa cấu hình" in info else "Gửi lỗi")
        note = info
    e = EmailHistory(order_id=data.order_id, recipient_name=data.recipient_name.strip(), recipient_email=data.recipient_email.strip(), subject=data.subject.strip(), body=data.body.strip(), status=final_status)
    db.add(e)
    db.commit()
    db.refresh(e)
    return {"email_id": e.email_id, "status": e.status, "message": note}

@app.delete("/api/emails/{email_id}")
def delete_email(email_id: int, db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    e = get_or_404(db, EmailHistory, EmailHistory.email_id, email_id, "Không tìm thấy email")
    db.delete(e)
    db.commit()
    return {"message": f"Đã xóa email #{email_id}!"}
