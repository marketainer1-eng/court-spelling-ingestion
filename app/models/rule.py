# app/models/rule.py
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


# ── ENUM 정의 (DDL과 1:1 대응) ────────────────────────────────

class RuleCategoryEnum(str, enum.Enum):
    legal_writing_convention = "legal_writing_convention"  # 1부
    punctuation = "punctuation"                            # 2부
    spelling_spacing = "spelling_spacing"                  # 3부
    term_purification = "term_purification"                # 4부


class RuleScopeEnum(str, enum.Enum):
    global_ = "global"
    document = "document"
    section = "section"


class RulePatternKindEnum(str, enum.Enum):
    exact = "exact"
    prefix = "prefix"
    suffix = "suffix"
    regex = "regex"
    contains = "contains"


class RuleActionTypeEnum(str, enum.Enum):
    replace = "replace"
    flag = "flag"
    suggest = "suggest"


class RuleConfidenceEnum(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class RuleExampleKindEnum(str, enum.Enum):
    wrong = "wrong"
    correct = "correct"
    context = "context"


class RuleOverrideActionEnum(str, enum.Enum):
    disable = "disable"
    replace = "replace"
    adjust_priority = "adjust_priority"


class RuleAuditChangeKindEnum(str, enum.Enum):
    created = "created"
    updated = "updated"
    deleted = "deleted"
    approved = "approved"
    rejected = "rejected"
    override_applied = "override_applied"
    override_removed = "override_removed"


class IngestJobStatusEnum(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    partial = "partial"


# ── SQLAlchemy 모델 ────────────────────────────────────────────

class RuleIngestJob(Base):
    """PDF 원본 등록 및 파이프라인 실행 이력."""

    __tablename__ = "rule_ingest_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    edition: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str] = mapped_column(Text, nullable=False)
    registration_number: Mapped[str] = mapped_column(Text, nullable=False)
    license_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[IngestJobStatusEnum] = mapped_column(
        Enum(IngestJobStatusEnum, name="ingest_job_status", create_type=False),
        nullable=False,
        default=IngestJobStatusEnum.pending,
    )
    total_pages: Mapped[int | None] = mapped_column(Integer)
    processed_pages: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    rule_sets: Mapped[list["RuleSet"]] = relationship("RuleSet", back_populates="ingest_job")


class RuleSet(Base):
    """룰 묶음 (자료집 단위 또는 4부 단위)."""

    __tablename__ = "rule_sets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ingest_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_ingest_jobs.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[RuleCategoryEnum] = mapped_column(
        Enum(RuleCategoryEnum, name="rule_category", create_type=False), nullable=False
    )
    version: Mapped[str] = mapped_column(Text, nullable=False, default="1.0.0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source_part: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    source_section: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("source_part BETWEEN 1 AND 4", name="chk_source_part_range"),
        Index("idx_rule_sets_category", "category"),
        Index("idx_rule_sets_active", "is_active"),
    )

    ingest_job: Mapped["RuleIngestJob"] = relationship("RuleIngestJob", back_populates="rule_sets")
    rules: Mapped[list["Rule"]] = relationship("Rule", back_populates="rule_set")
    chunks: Mapped[list["RuleChunk"]] = relationship("RuleChunk", back_populates="rule_set")


class Rule(Base):
    """개별 교정 룰. auto_apply 기본값 false, needs_review 기본값 true."""

    __tablename__ = "rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_sets.id", ondelete="RESTRICT"), nullable=False
    )
    rule_type: Mapped[RuleActionTypeEnum] = mapped_column(
        Enum(RuleActionTypeEnum, name="rule_action_type", create_type=False), nullable=False
    )
    scope: Mapped[RuleScopeEnum] = mapped_column(
        Enum(RuleScopeEnum, name="rule_scope", create_type=False),
        nullable=False,
        default=RuleScopeEnum.global_,
    )
    category: Mapped[RuleCategoryEnum] = mapped_column(
        Enum(RuleCategoryEnum, name="rule_category", create_type=False), nullable=False
    )
    pattern_kind: Mapped[RulePatternKindEnum] = mapped_column(
        Enum(RulePatternKindEnum, name="rule_pattern_kind", create_type=False),
        nullable=False,
        default=RulePatternKindEnum.exact,
    )
    wrong_pattern: Mapped[str] = mapped_column(Text, nullable=False)
    right_pattern: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False)
    source_section: Mapped[str | None] = mapped_column(Text)
    source_item_id: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    confidence: Mapped[RuleConfidenceEnum] = mapped_column(
        Enum(RuleConfidenceEnum, name="rule_confidence", create_type=False),
        nullable=False,
        default=RuleConfidenceEnum.medium,
    )
    auto_apply: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    hanja_preserved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("priority BETWEEN 0 AND 10000", name="chk_priority_range"),
        CheckConstraint("source_page > 0", name="chk_source_page_positive"),
        CheckConstraint(
            "rule_type != 'replace' OR right_pattern IS NOT NULL",
            name="chk_replace_needs_right_pattern",
        ),
        Index("idx_rules_rule_set", "rule_set_id"),
        Index("idx_rules_category", "category"),
        Index("idx_rules_wrong_pattern", "wrong_pattern"),
        Index("idx_rules_active", "is_active"),
        Index("idx_rules_needs_review", "needs_review"),
    )

    rule_set: Mapped["RuleSet"] = relationship("RuleSet", back_populates="rules")
    examples: Mapped[list["RuleExample"]] = relationship("RuleExample", back_populates="rule", cascade="all, delete-orphan")
    exceptions: Mapped[list["RuleException"]] = relationship("RuleException", back_populates="rule", cascade="all, delete-orphan")
    synonyms: Mapped[list["RuleSynonym"]] = relationship("RuleSynonym", back_populates="rule", cascade="all, delete-orphan")
    overrides: Mapped[list["RuleOverride"]] = relationship("RuleOverride", back_populates="rule", cascade="all, delete-orphan")
    chunks: Mapped[list["RuleChunk"]] = relationship("RuleChunk", back_populates="rule", cascade="all, delete-orphan")


class RuleExample(Base):
    """룰의 예문 (원문 그대로 보존)."""

    __tablename__ = "rule_examples"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rules.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[RuleExampleKindEnum] = mapped_column(
        Enum(RuleExampleKindEnum, name="rule_example_kind", create_type=False), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False)
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("source_page > 0", name="chk_example_source_page"),
        Index("idx_rule_examples_rule", "rule_id"),
    )

    rule: Mapped["Rule"] = relationship("Rule", back_populates="examples")


class RuleException(Base):
    """룰 예외."""

    __tablename__ = "rule_exceptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rules.id", ondelete="CASCADE"), nullable=False
    )
    exception_pattern: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("source_page > 0", name="chk_exception_source_page"),
        Index("idx_rule_exceptions_rule", "rule_id"),
    )

    rule: Mapped["Rule"] = relationship("Rule", back_populates="exceptions")


class RuleSynonym(Base):
    """동의어/유사표현."""

    __tablename__ = "rule_synonyms"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rules.id", ondelete="CASCADE"), nullable=False
    )
    synonym: Mapped[str] = mapped_column(Text, nullable=False)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("source_page > 0", name="chk_synonym_source_page"),
        UniqueConstraint("rule_id", "synonym", name="uq_rule_synonyms"),
        Index("idx_rule_synonyms_rule", "rule_id"),
    )

    rule: Mapped["Rule"] = relationship("Rule", back_populates="synonyms")


class RuleOverride(Base):
    """개별 룰 override (시스템 전역)."""

    __tablename__ = "rule_overrides"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rules.id", ondelete="CASCADE"), nullable=False
    )
    override_action: Mapped[RuleOverrideActionEnum] = mapped_column(
        Enum(RuleOverrideActionEnum, name="rule_override_action", create_type=False), nullable=False
    )
    override_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(Text, nullable=False, default="system")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("idx_rule_overrides_rule", "rule_id"),
        Index("idx_rule_overrides_active", "is_active"),
    )

    rule: Mapped["Rule"] = relationship("Rule", back_populates="overrides")


class RuleAuditLog(Base):
    """모든 룰 변경 이력 (불변 로그)."""

    __tablename__ = "rule_audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    change_kind: Mapped[RuleAuditChangeKindEnum] = mapped_column(
        Enum(RuleAuditChangeKindEnum, name="rule_audit_change_kind", create_type=False),
        nullable=False,
    )
    before_json: Mapped[dict | None] = mapped_column(JSONB)
    after_json: Mapped[dict | None] = mapped_column(JSONB)
    changed_by: Mapped[str] = mapped_column(Text, nullable=False, default="system")
    change_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        Index("idx_audit_logs_rule", "rule_id"),
        Index("idx_audit_logs_created", "created_at"),
    )


class RuleChunk(Base):
    """RAG용 텍스트 청크 + pgvector 임베딩 (BGE-M3, dim=1024)."""

    __tablename__ = "rule_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rules.id", ondelete="CASCADE")
    )
    rule_set_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rule_sets.id", ondelete="CASCADE")
    )
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    source_page: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024))
    embedding_model: Mapped[str] = mapped_column(Text, nullable=False, default="BAAI/bge-m3")
    embedding_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_json: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("source_page > 0", name="chk_chunk_source_page"),
        Index("idx_rule_chunks_rule", "rule_id"),
        Index("idx_rule_chunks_rule_set", "rule_set_id"),
    )

    rule: Mapped["Rule | None"] = relationship("Rule", back_populates="chunks")
    rule_set: Mapped["RuleSet | None"] = relationship("RuleSet", back_populates="chunks")
