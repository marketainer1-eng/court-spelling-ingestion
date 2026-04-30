# tests/integration/conftest.py
"""
통합 테스트 전용 SQLite 픽스처.

루트 conftest.py의 engine/db 픽스처를 override 한다.
JSONB → JSON, Vector → Text 패치를 create_all 이전에 적용한다.
파일 기반 SQLite 를 사용하여 같은 connection 공유 문제를 회피한다.
"""
from __future__ import annotations

import os
import tempfile
from collections.abc import Generator

import pytest
from sqlalchemy import JSON, Text, create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.models.rule  # noqa: F401 – Base.metadata 채우기
from app.db.base import Base


def _make_sqlite_engine():
    """JSONB/Vector 패치 후 파일 기반 SQLite 엔진 반환."""
    db_fd, db_path = tempfile.mkstemp(suffix=".integration.sqlite3")
    os.close(db_fd)
    url = f"sqlite:///{db_path}?check_same_thread=False"
    engine = create_engine(url, echo=False)

    # SQLite 비호환 타입 패치 (create_all 이전)
    for table in Base.metadata.tables.values():
        for col in table.columns:
            type_name = col.type.__class__.__name__
            if type_name == "Vector":
                col.type = Text()
            elif type_name == "JSONB":
                col.type = JSON()

    Base.metadata.create_all(bind=engine)
    return engine, db_path


# 모듈 스코프 엔진 (통합 테스트 전체에서 공유)
_engine, _db_path = _make_sqlite_engine()
_SessionLocal = sessionmaker(bind=_engine, autocommit=False, autoflush=False)


@pytest.fixture(scope="session")
def engine():
    """루트 conftest engine 픽스처를 override."""
    yield _engine
    _engine.dispose()
    try:
        os.unlink(_db_path)
    except OSError:
        pass


@pytest.fixture
def db(engine) -> Generator[Session, None, None]:
    """
    루트 conftest db 픽스처를 override.
    각 테스트마다 독립 트랜잭션 + 롤백.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()
