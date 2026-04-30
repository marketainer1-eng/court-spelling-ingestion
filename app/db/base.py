# app/db/base.py
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings

settings = get_settings()

def _create_engine():
    """DB URL에 따라 적절한 엔진을 생성한다 (SQLite는 pool 옵션 제외)."""
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        return create_engine(url, echo=settings.APP_DEBUG)
    return create_engine(
        url,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
        pool_pre_ping=True,
        echo=settings.APP_DEBUG,
    )


engine = _create_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass
