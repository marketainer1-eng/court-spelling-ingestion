# app/api/schemas/rule.py
"""
Pydantic 2.x 모델 정의.

검증 규칙:
- rule_type=replace 인 경우 right_pattern 필수
- priority 0~10000
- override_action=replace 이면 override_value 필수
- override_action=adjust_priority 이면 override_value가 정수 문자열이어야 함
- 추출 시 auto_apply=false, needs_review=true 강제
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.schemas.enums import (
    IngestJobStatus,
    RuleActionType,
    RuleAuditChangeKind,
    RuleCategory,
    RuleConfidence,
    RuleExampleKind,
    RuleOverrideAction,
    RulePatternKind,
    RuleScope,
)


# ── 공통 베이스 ────────────────────────────────────────────────

class _OrmBase(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# ── RuleSource ─────────────────────────────────────────────────

class RuleSource(BaseModel):
    """룰 출처 정보. 모든 룰은 source_page를 반드시 포함해야 한다."""
    title: str = Field(..., description="자료집 제목 (원문 그대로)")
    edition: str = Field(..., description="판 정보 (예: 제2전정판)")
    publisher: str = Field(..., description="발간 주체 (예: 법원도서관)")
    registration_number: str = Field(..., description="발간등록번호")
    source_page: int = Field(..., gt=0, description="출처 페이지 번호 (1-based)")
    source_section: str | None = Field(None, description="출처 섹션명")
    source_item_id: str | None = Field(None, description="자료집 내 항목 식별자")


# ── RuleExample ────────────────────────────────────────────────

class RuleExampleIn(BaseModel):
    kind: RuleExampleKind
    text: str = Field(..., min_length=1, description="예문 원문 (절대 요약/변환 금지)")
    source_page: int = Field(..., gt=0)
    display_order: int = Field(0, ge=0)


class RuleExampleOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    kind: RuleExampleKind
    text: str
    source_page: int
    display_order: int
    created_at: datetime


# ── RuleException ──────────────────────────────────────────────

class RuleExceptionIn(BaseModel):
    exception_pattern: str = Field(..., min_length=1)
    description: str = Field(..., min_length=1)
    source_page: int = Field(..., gt=0)


class RuleExceptionOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    exception_pattern: str
    description: str
    source_page: int
    created_at: datetime


# ── RuleSynonym ────────────────────────────────────────────────

class RuleSynonymIn(BaseModel):
    synonym: str = Field(..., min_length=1)
    source_page: int = Field(..., gt=0)


class RuleSynonymOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    synonym: str
    source_page: int
    created_at: datetime


# ── Rule ───────────────────────────────────────────────────────

class RuleBase(BaseModel):
    rule_type: RuleActionType
    scope: RuleScope = RuleScope.global_
    category: RuleCategory
    pattern_kind: RulePatternKind = RulePatternKind.exact
    wrong_pattern: str = Field(..., min_length=1, description="틀린 표현 (원문 그대로)")
    right_pattern: str | None = Field(None, description="올바른 표현 (rule_type=replace 시 필수)")
    description: str = Field(..., min_length=1, description="룰 설명 (원문 그대로)")
    rationale: str | None = Field(None, description="근거 원문 (원문 그대로, 요약 금지)")
    source_page: int = Field(..., gt=0, description="출처 페이지 번호 필수")
    source_section: str | None = None
    source_item_id: str | None = None
    priority: int = Field(100, ge=0, le=10000, description="기본값 100. 추출 단계에서 임의 변경 금지")
    confidence: RuleConfidence = RuleConfidence.medium
    hanja_preserved: bool = Field(False, description="한자 보존 표시 (한글로만 변환 금지)")

    @model_validator(mode="after")
    def validate_replace_needs_right_pattern(self) -> "RuleBase":
        if self.rule_type == RuleActionType.replace and not self.right_pattern:
            raise ValueError("rule_type=replace 인 경우 right_pattern은 필수입니다.")
        return self


class RuleCreate(RuleBase):
    rule_set_id: uuid.UUID
    examples: list[RuleExampleIn] = Field(default_factory=list)
    exceptions: list[RuleExceptionIn] = Field(default_factory=list)
    synonyms: list[RuleSynonymIn] = Field(default_factory=list)
    # 추출 단계에서 auto_apply, needs_review는 항상 이 값으로 강제된다
    auto_apply: bool = Field(False, description="추출 단계 강제값: false")
    needs_review: bool = Field(True, description="추출 단계 강제값: true")

    @model_validator(mode="after")
    def enforce_extraction_defaults(self) -> "RuleCreate":
        """추출 시 auto_apply=false, needs_review=true 강제."""
        object.__setattr__(self, "auto_apply", False)
        object.__setattr__(self, "needs_review", True)
        return self


class RuleUpdate(BaseModel):
    """감수 후 업데이트 전용. auto_apply 변경은 감수 완료 후에만 허용."""
    right_pattern: str | None = None
    description: str | None = None
    rationale: str | None = None
    priority: int | None = Field(None, ge=0, le=10000)
    confidence: RuleConfidence | None = None
    is_active: bool | None = None
    needs_review: bool | None = None
    # auto_apply=true 설정은 감수 완료(needs_review=false) 후에만 허용
    auto_apply: bool | None = None
    hanja_preserved: bool | None = None

    @model_validator(mode="after")
    def validate_auto_apply_requires_review_done(self) -> "RuleUpdate":
        if self.auto_apply is True and self.needs_review is not False:
            raise ValueError(
                "auto_apply=true 설정은 needs_review=false와 함께 지정해야 합니다. "
                "감수 완료 후에만 auto_apply 활성화가 가능합니다."
            )
        return self


class RuleOut(_OrmBase):
    id: uuid.UUID
    rule_set_id: uuid.UUID
    rule_type: RuleActionType
    scope: RuleScope
    category: RuleCategory
    pattern_kind: RulePatternKind
    wrong_pattern: str
    right_pattern: str | None
    description: str
    rationale: str | None
    source_page: int
    source_section: str | None
    source_item_id: str | None
    priority: int
    confidence: RuleConfidence
    auto_apply: bool
    needs_review: bool
    is_active: bool
    hanja_preserved: bool
    created_at: datetime
    updated_at: datetime
    examples: list[RuleExampleOut] = Field(default_factory=list)
    exceptions: list[RuleExceptionOut] = Field(default_factory=list)
    synonyms: list[RuleSynonymOut] = Field(default_factory=list)


# ── RuleSet ────────────────────────────────────────────────────

class RuleSetBase(BaseModel):
    name: str = Field(..., min_length=1)
    description: str | None = None
    category: RuleCategory
    version: str = "1.0.0"
    source_part: int = Field(..., ge=1, le=4, description="자료집 부 번호 (1~4)")
    source_section: str | None = None


class RuleSetCreate(RuleSetBase):
    ingest_job_id: uuid.UUID


class RuleSetUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    version: str | None = None
    is_active: bool | None = None


class RuleSetOut(_OrmBase):
    id: uuid.UUID
    ingest_job_id: uuid.UUID
    name: str
    description: str | None
    category: RuleCategory
    version: str
    is_active: bool
    source_part: int
    source_section: str | None
    created_at: datetime
    updated_at: datetime


# ── RuleOverride ───────────────────────────────────────────────

class RuleOverrideBase(BaseModel):
    rule_id: uuid.UUID
    override_action: RuleOverrideAction
    override_value: str | None = None
    reason: str = Field(..., min_length=1, description="override 사유 필수")
    created_by: str = "system"

    @model_validator(mode="after")
    def validate_override_action_fields(self) -> "RuleOverrideBase":
        if self.override_action == RuleOverrideAction.replace and not self.override_value:
            raise ValueError("override_action=replace 이면 override_value(대체 패턴)가 필수입니다.")
        if self.override_action == RuleOverrideAction.adjust_priority:
            if not self.override_value:
                raise ValueError(
                    "override_action=adjust_priority 이면 override_value(새 우선순위)가 필수입니다."
                )
            try:
                val = int(self.override_value)
                if not (0 <= val <= 10000):
                    raise ValueError()
            except (ValueError, TypeError):
                raise ValueError(
                    "override_action=adjust_priority 의 override_value는 0~10000 사이 정수 문자열이어야 합니다."
                )
        return self


class RuleOverrideCreate(RuleOverrideBase):
    pass


class RuleOverrideOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    override_action: RuleOverrideAction
    override_value: str | None
    reason: str
    created_by: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ── RuleAuditLog ───────────────────────────────────────────────

class RuleAuditLogIn(BaseModel):
    rule_id: uuid.UUID
    change_kind: RuleAuditChangeKind
    before_json: dict[str, Any] | None = None
    after_json: dict[str, Any] | None = None
    changed_by: str = "system"
    change_reason: str | None = None


class RuleAuditLogOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID
    change_kind: RuleAuditChangeKind
    before_json: dict[str, Any] | None
    after_json: dict[str, Any] | None
    changed_by: str
    change_reason: str | None
    created_at: datetime


# ── RuleChunk ──────────────────────────────────────────────────

class RuleChunkIn(BaseModel):
    rule_id: uuid.UUID | None = None
    rule_set_id: uuid.UUID | None = None
    chunk_text: str = Field(..., min_length=1)
    chunk_index: int = Field(0, ge=0)
    source_page: int = Field(..., gt=0)
    embedding_model: str = "BAAI/bge-m3"
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class RuleChunkOut(_OrmBase):
    id: uuid.UUID
    rule_id: uuid.UUID | None
    rule_set_id: uuid.UUID | None
    chunk_text: str
    chunk_index: int
    source_page: int
    embedding_model: str
    embedding_at: datetime | None
    metadata_json: dict[str, Any]
    created_at: datetime
    # embedding 벡터는 API 응답에서 기본 제외 (대용량)
    embedding: list[float] | None = Field(None, exclude=True)


# ── RuleIngestJob ──────────────────────────────────────────────

class RuleIngestJobIn(BaseModel):
    source_path: str = Field(..., min_length=1)
    sha256: str = Field(..., min_length=64, max_length=64)
    title: str = Field(..., min_length=1)
    edition: str = Field(..., min_length=1)
    publisher: str = Field(..., min_length=1)
    registration_number: str = Field(..., min_length=1)
    license_review_required: bool = True
    total_pages: int | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class RuleIngestJobOut(_OrmBase):
    id: uuid.UUID
    source_path: str
    sha256: str
    title: str
    edition: str
    publisher: str
    registration_number: str
    license_review_required: bool
    status: IngestJobStatus
    total_pages: int | None
    processed_pages: int
    error_message: str | None
    metadata_json: dict[str, Any]
    ingested_at: datetime
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


# ── RuleSetImportPayload ───────────────────────────────────────

class RuleSetImportPayload(BaseModel):
    """감수 결과 반영 시 사용하는 일괄 import payload."""
    rule_set: RuleSetCreate
    rules: list[RuleCreate] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_all_rules_have_source_page(self) -> "RuleSetImportPayload":
        for i, rule in enumerate(self.rules):
            if rule.source_page <= 0:
                raise ValueError(f"rules[{i}]: source_page는 1 이상이어야 합니다. 출처 페이지 없는 룰 생성 금지.")
        return self


# ── RuleMatch / CorrectionResult ──────────────────────────────

class RuleMatchPosition(BaseModel):
    """문서 내 매칭 위치."""
    start: int = Field(..., ge=0, description="문자 오프셋 (0-based)")
    end: int = Field(..., ge=0, description="문자 오프셋 (exclusive)")
    line: int | None = Field(None, ge=1, description="줄 번호 (1-based)")
    column: int | None = Field(None, ge=0, description="열 번호 (0-based)")


class RuleMatch(BaseModel):
    """단일 교정 매칭 결과."""
    rule_id: uuid.UUID
    rule_type: RuleActionType
    wrong_pattern: str
    right_pattern: str | None
    matched_text: str
    position: RuleMatchPosition
    confidence: RuleConfidence
    auto_apply: bool
    needs_review: bool
    description: str
    source_page: int


class CorrectionResult(BaseModel):
    """문서 전체 교정 결과."""
    document_id: str
    total_matches: int
    auto_applicable: int = Field(0, description="auto_apply=true 매칭 수 (현재는 항상 0)")
    review_required: int = Field(0, description="needs_review=true 매칭 수")
    matches: list[RuleMatch] = Field(default_factory=list)
    processed_at: datetime


# ── 페이지네이션 공통 ──────────────────────────────────────────

class PaginatedResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[Any]
