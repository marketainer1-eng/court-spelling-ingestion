# tests/conftest.py
from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.rule import (  # noqa: F401 – 모델 등록
    Rule,
    RuleAuditLog,
    RuleChunk,
    RuleExample,
    RuleException,
    RuleIngestJob,
    RuleOverride,
    RuleSet,
    RuleSynonym,
)

# ── 테스트용 인메모리 SQLite ───────────────────────────────────
# pgvector 미지원 → Vector 컬럼 타입만 swap
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="session")
def engine():
    """세션 전체에서 공유하는 인메모리 SQLite 엔진."""
    from sqlalchemy import event as sa_event

    eng = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
    )

    # pgvector Vector 컬럼을 SQLite TEXT로 대체
    from pgvector.sqlalchemy import Vector
    from sqlalchemy import Text
    from sqlalchemy.dialects import sqlite

    @sa_event.listens_for(eng, "connect")
    def set_sqlite_pragma(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # SQLite에서는 ENUM을 VARCHAR로 처리
    # pgvector Vector → TEXT (검색 테스트 불가, 모델 CRUD만 검증)
    Base.metadata.create_all(
        bind=eng,
        checkfirst=True,
    )
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine) -> Generator[Session, None, None]:
    """테스트마다 독립된 트랜잭션 + 롤백."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    yield session
    session.close()
    transaction.rollback()
    connection.close()


# ── 공통 픽스처 ───────────────────────────────────────────────

@pytest.fixture
def sample_ingest_job(db: Session) -> RuleIngestJob:
    """테스트용 RuleIngestJob 인스턴스."""
    from datetime import datetime, timezone
    from app.models.rule import IngestJobStatusEnum

    job = RuleIngestJob(
        id=uuid.uuid4(),
        source_path="/data/court_spelling/raw/test.pdf",
        sha256="a" * 64,
        title="법원 맞춤법 자료집",
        edition="제2전정판",
        publisher="법원도서관",
        registration_number="32-9740124-001647-01",
        license_review_required=True,
        status=IngestJobStatusEnum.pending,
        metadata_json={},
        ingested_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job


@pytest.fixture
def sample_rule_set(db: Session, sample_ingest_job: RuleIngestJob) -> RuleSet:
    """테스트용 RuleSet 인스턴스 (spelling_spacing 카테고리)."""
    from app.models.rule import RuleCategoryEnum

    rule_set = RuleSet(
        id=uuid.uuid4(),
        ingest_job_id=sample_ingest_job.id,
        name="3부 맞춤법·띄어쓰기",
        category=RuleCategoryEnum.spelling_spacing,
        version="1.0.0",
        is_active=False,
        source_part=3,
    )
    db.add(rule_set)
    db.flush()
    return rule_set


@pytest.fixture
def sample_rule(db: Session, sample_rule_set: RuleSet) -> Rule:
    """테스트용 Rule 인스턴스."""
    from app.models.rule import (
        RuleActionTypeEnum,
        RuleCategoryEnum,
        RuleConfidenceEnum,
        RulePatternKindEnum,
        RuleScopeEnum,
    )

    rule = Rule(
        id=uuid.uuid4(),
        rule_set_id=sample_rule_set.id,
        rule_type=RuleActionTypeEnum.replace,
        scope=RuleScopeEnum.global_,
        category=RuleCategoryEnum.spelling_spacing,
        pattern_kind=RulePatternKindEnum.exact,
        wrong_pattern="안되",
        right_pattern="안 돼",
        description="'안되'는 '안 돼'로 띄어 써야 한다.",
        rationale="표준국어대사전 기준",
        source_page=42,
        priority=100,
        confidence=RuleConfidenceEnum.high,
        auto_apply=False,
        needs_review=True,
        is_active=False,
        hanja_preserved=False,
    )
    db.add(rule)
    db.flush()
    return rule
