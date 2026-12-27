"""Settings, database session, security helpers, rate limiting and errors."""
import logging
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import bcrypt
import jwt
from fastapi import Request
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://civiclens:civiclens@localhost:5432/civiclens"
    jwt_secret: str = ""
    jwt_expire_minutes: int = 120
    cors_origins: str = "http://localhost:5173"
    rate_limit_enabled: bool = True

    vercel: str = ""  # set automatically by Vercel

    storage_backend: str = "local"  # local | database | s3
    upload_dir: str = "./uploads"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    max_image_mb: int = 8
    max_audio_mb: int = 10
    max_images_per_report: int = 4

    image_provider: str = "demo"  # demo | huggingface | llm
    text_provider: str = "demo"  # demo | llm
    transcription_provider: str = "none"  # none | huggingface
    similarity_provider: str = "lexical"  # lexical | huggingface
    hf_image_model: str = "openai/clip-vit-base-patch32"
    hf_text_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    hf_asr_model: str = "openai/whisper-small"
    llm_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"
    llm_base_url: str = "https://api.anthropic.com"

    confidence_threshold: float = 0.55
    duplicate_radius_m: float = 150
    duplicate_threshold: float = 0.55


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if len(s.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET must be set to at least 32 characters (see .env.example).")
    # Hosted providers hand out postgres:// or postgresql:// strings; SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if s.database_url.startswith(prefix):
            s.database_url = "postgresql+psycopg://" + s.database_url[len(prefix):]
    if s.vercel and s.storage_backend == "local":
        raise RuntimeError("Vercel cannot keep files on disk. Set STORAGE_BACKEND=database or s3.")
    return s


class Base(DeclarativeBase):
    pass


_engine = None
_maker = None


def get_engine():
    global _engine, _maker
    if _engine is None:
        s = get_settings()
        options: dict = {"pool_pre_ping": True}
        if s.vercel:
            # The provider's pooler does the pooling, and transaction poolers reject prepared statements.
            options = {"poolclass": NullPool, "connect_args": {"prepare_threshold": None}}
        _engine = create_engine(s.database_url, **options)
        _maker = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def new_session() -> Session:
    get_engine()
    return _maker()


def get_db():
    db = new_session()
    try:
        yield db
    finally:
        db.close()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int, token_version: int) -> str:
    s = get_settings()
    payload = {"sub": str(user_id), "ver": token_version, "exp": utcnow() + timedelta(minutes=s.jwt_expire_minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})


class AppError(Exception):
    def __init__(self, status: int, message: str, code: str = "error"):
        self.status, self.message, self.code = status, message, code


log = logging.getLogger("civiclens")

_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(name: str, limit: int, seconds: int):
    """Sliding-window limiter. In-memory, so it applies per server process."""

    def dependency(request: Request):
        if not get_settings().rate_limit_enabled:
            return
        client = request.client.host if request.client else "?"
        if get_settings().vercel:  # Vercel overwrites this header, so it can be trusted there
            client = request.headers.get("x-forwarded-for", client).split(",")[0].strip()
        key = f"{name}:{client}"
        now = time.monotonic()
        q = _hits[key]
        while q and q[0] <= now - seconds:
            q.popleft()
        if len(q) >= limit:
            raise AppError(429, "Too many requests. Please wait and try again.", "rate_limited")
        q.append(now)

    return dependency
