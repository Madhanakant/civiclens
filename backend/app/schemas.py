from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import Category, Role, Status


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def check_password(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    if not (any(c.isalpha() for c in value) and any(c.isdigit() for c in value)):
        raise ValueError("Password needs at least one letter and one number")
    return value


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    _password = field_validator("password")(check_password)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=30)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=72)

    _password = field_validator("new_password")(check_password)


class UserOut(Out):
    id: int
    email: str
    name: str
    phone: str
    role: Role
    department_id: int | None
    is_active: bool
    is_demo: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    user: UserOut


class UserAdminIn(BaseModel):
    role: Role
    department_id: int | None = None
    is_active: bool = True


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)
    is_active: bool = True


class DepartmentOut(Out):
    id: int
    name: str
    description: str
    is_active: bool


class CategoryIn(BaseModel):
    category: Category


class StatusIn(BaseModel):
    status: Status
    note: str = Field(default="", max_length=2000)
    apply_to_linked: bool = False


class AssignIn(BaseModel):
    department_id: int
    officer_id: int | None = None


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ReviewIn(BaseModel):
    confirm: bool
