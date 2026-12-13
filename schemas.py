# schemas.py - Validation dữ liệu vào bằng Pydantic v2
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field, field_validator

class PriorityEnum(str, Enum):
    HIGH, MEDIUM, LOW = "High", "Medium", "Low"

class OrderStatusEnum(str, Enum):
    PENDING, PROCESSING, COMPLETED, CANCELLED = "Pending", "Processing", "Completed", "Cancelled"

def _strip_required(v: str, min_len: int = 1, msg: str = "Không được để trống") -> str:
    s = v.strip()
    if len(s) < min_len:
        raise ValueError(msg)
    return s

class OrderCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=150)
    product_description: str = Field(..., min_length=3, max_length=2000)
    priority: Optional[PriorityEnum] = None
    status: OrderStatusEnum = OrderStatusEnum.PENDING
    auto_predict: bool = False

    @field_validator("customer_name", "product_description")
    @classmethod
    def check_text(cls, v: str) -> str:
        return _strip_required(v)

class OrderUpdate(BaseModel):
    customer_name: Optional[str] = Field(None, min_length=2, max_length=150)
    product_description: Optional[str] = Field(None, min_length=3, max_length=2000)
    priority: Optional[PriorityEnum] = None
    status: Optional[OrderStatusEnum] = None

    @field_validator("customer_name", "product_description")
    @classmethod
    def check_opt(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else _strip_required(v)

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=120)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=100)

    @field_validator("username")
    @classmethod
    def check_user(cls, v: str) -> str:
        s = v.strip().lower()
        if " " in s or len(s) < 3:
            raise ValueError("Tên đăng nhập tối thiểu 3 ký tự, không có khoảng trắng")
        return s

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        s = v.strip().lower()
        if "@" not in s or "." not in s.split("@")[-1]:
            raise ValueError("Email không hợp lệ")
        return s

    @field_validator("full_name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return _strip_required(v, 2, "Họ tên tối thiểu 2 ký tự")

class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=1, max_length=100)

class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)

class ResetPasswordRequest(BaseModel):
    identifier: str = Field(..., min_length=2, max_length=120)
    otp_code: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=6, max_length=100)

class PredictRequest(BaseModel):
    product_description: str = Field(..., min_length=3, max_length=2000)
    customer_name: Optional[str] = Field("", max_length=150)

    @field_validator("product_description")
    @classmethod
    def check_desc(cls, v: str) -> str:
        return _strip_required(v, 3, "Mô tả sản phẩm tối thiểu 3 ký tự")
