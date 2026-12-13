# main.py - FastAPI Backend (Auth, Stats, Model 1 ML, CRUD & Filter)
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
from ml_model import LABELS, OrderPriorityModel, load_or_train_model, train_and_save_model
from models import Order, User
from schemas import (
    ForgotPasswordRequest, LoginRequest, OrderCreate, OrderUpdate,
    PredictRequest, RegisterRequest, ResetPasswordRequest,
)
from security import (
    create_access_token, generate_otp_code, hash_password,
    logger, verify_access, verify_password,
)

app = FastAPI(title="Quản lý & Phân loại Đơn hàng (ASM 2)", version="2.0.0")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
Base.metadata.create_all(bind=engine)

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

def _init_data():
    db = SessionLocal()
    try:
        if not db.query(User).filter(User.username == "admin").first():
            db.add(User(username="admin", email="admin@orderai.vn", full_name="Quản trị viên Hệ thống", password_hash=hash_password("admin123"), role="admin"))
            db.commit()
        if db.query(func.count(Order.order_id)).scalar() == 0:
            n = _load_csv_to_db(db, limit=1230, reset=False)
            if n:
                logger.info(f"Tự động nạp {n} đơn hàng mẫu từ CSV vào Database.")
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
    logger.info(f"Tạo OTP khôi phục cho {u.username}: {otp}")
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

# 3. Thống kê & Biểu đồ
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

# 4. Model 1 - Dự đoán, Đánh giá & Huấn luyện lại
@app.post("/api/ml/predict")
def predict_order_priority(req: PredictRequest, _: Dict = Depends(verify_access)):
    return priority_model.predict(req.product_description, req.customer_name or "")

@app.get("/api/ml/evaluation")
def get_model_evaluation(_: Dict = Depends(verify_access)):
    return priority_model.metrics

@app.post("/api/ml/retrain")
def retrain_model(source: str = "database", db: Session = Depends(get_db), _: Dict = Depends(verify_access)):
    global priority_model
    samples = None
    src_name = "orders_dataset.csv"
    if source == "database":
        rows = [(d.strip(), (c or "").strip(), p) for d, c, p in db.query(Order.product_description, Order.customer_name, Order.priority).all() if d and p in LABELS]
        if len(rows) >= 30:
            samples, src_name = rows, "Database hiện tại"
    priority_model = train_and_save_model(samples=samples, source_name=src_name)
    return {"message": "Đã huấn luyện lại Model 1 thành công!", "metrics": priority_model.metrics}

# 5. Quản lý Đơn hàng (Lọc, CRUD & Nạp CSV)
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
    count = _load_csv_to_db(db, limit=limit, reset=reset)
    return {"message": f"Đã nạp thành công {count} đơn hàng!"}
