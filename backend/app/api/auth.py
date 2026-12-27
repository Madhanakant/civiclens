from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import AppError, create_token, get_db, hash_password, rate_limit, verify_password
from ..models import User
from ..schemas import LoginIn, PasswordIn, ProfileIn, RegisterIn, TokenOut, UserOut
from ..services.reports import audit
from .deps import current_user

router = APIRouter(prefix="/auth", tags=["auth"])
_DUMMY_HASH = hash_password("timing-equaliser-1")


def token_response(user: User):
    return {"access_token": create_token(user.id, user.token_version), "user": user}


@router.post("/register", response_model=TokenOut, status_code=201, dependencies=[Depends(rate_limit("register", 10, 3600))])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    # Self-registration always creates a citizen. Only an admin can grant other roles.
    user = User(name=body.name.strip(), email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        raise AppError(409, "An account with that email already exists", "email_taken") from exc
    return token_response(user)


@router.post("/login", response_model=TokenOut, dependencies=[Depends(rate_limit("login", 10, 300))])
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        raise AppError(401, "Incorrect email or password", "bad_credentials")
    return token_response(user)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Revokes every token issued to this account."""
    user.token_version += 1
    db.commit()


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name, user.phone = body.name.strip(), body.phone.strip()
    db.commit()
    return user


@router.post("/password", response_model=TokenOut, dependencies=[Depends(rate_limit("password", 5, 300))])
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "Current password is incorrect", "bad_credentials")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    audit(db, user, "user.password_changed", f"user:{user.id}")
    db.commit()
    return token_response(user)
