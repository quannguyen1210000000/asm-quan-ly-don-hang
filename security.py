# security.py - PBKDF2, Bearer Token (HMAC-SHA256), OTP, X-API-Key & Logging
import base64, hashlib, hmac, json, logging, os, secrets, time
from pathlib import Path
from typing import Dict, Optional
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

SECRET_API_KEY = os.getenv("SECRET_API_KEY", "order-ai-secret-key-2026").strip()
AUTH_SECRET_KEY = os.getenv("AUTH_SECRET_KEY", SECRET_API_KEY + "-auth-jwt").strip()
TOKEN_EXPIRE = 86400

handlers = [logging.StreamHandler()]
if not os.getenv("VERCEL"):
    handlers.append(logging.FileHandler(BASE_DIR / "app.log", encoding="utf-8"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", handlers=handlers)
logger = logging.getLogger("order_asm")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt, digest = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
        return secrets.compare_digest(dk.hex(), digest)
    except Exception:
        return False

def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")

def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def create_access_token(user_id: int, username: str, email: str, full_name: str, role: str) -> str:
    payload = {"sub": user_id, "username": username, "email": email, "full_name": full_name, "role": role, "exp": int(time.time()) + TOKEN_EXPIRE}
    body = _b64e(json.dumps(payload, separators=(",", ":")).encode())
    sig = hmac.new(AUTH_SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"

def decode_access_token(token: str) -> Optional[Dict]:
    try:
        body, sig = token.split(".", 1)
        exp_sig = _b64e(hmac.new(AUTH_SECRET_KEY.encode(), body.encode(), hashlib.sha256).digest())
        if not secrets.compare_digest(exp_sig, sig):
            return None
        payload = json.loads(_b64d(body).decode())
        return payload if int(payload.get("exp", 0)) >= int(time.time()) else None
    except Exception:
        return None

def generate_otp_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"

def verify_access(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    api_key: Optional[str] = Depends(api_key_header),
) -> Dict:
    if credentials and credentials.credentials:
        p = decode_access_token(credentials.credentials)
        if p:
            return {"auth_type": "bearer", "user_id": p["sub"], "username": p["username"], "email": p["email"], "full_name": p["full_name"], "role": p["role"]}
        logger.warning("Bearer Token không hợp lệ hoặc đã hết hạn")
        raise HTTPException(status_code=401, detail="Phiên đăng nhập hết hạn. Vui lòng đăng nhập lại!")
    if api_key and secrets.compare_digest(api_key, SECRET_API_KEY):
        return {"auth_type": "api_key", "user_id": None, "username": "api-key-client", "email": "api@orderai.vn", "full_name": "API Key Client", "role": "admin"}
    logger.warning("Truy cập bị từ chối do chưa đăng nhập hoặc sai X-API-Key")
    raise HTTPException(status_code=401, detail="Vui lòng đăng nhập hoặc cung cấp X-API-Key hợp lệ!")
