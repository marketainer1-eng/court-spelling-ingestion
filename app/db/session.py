# app/db/session.py
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy.orm import Session

from app.db.base import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: DB 세션을 yield하고 요청 완료 후 반드시 닫는다."""
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()
