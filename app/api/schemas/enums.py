# app/api/schemas/enums.py
"""
Pydantic ENUM 정의 – SQLAlchemy 모델의 Python enum과 1:1 대응.
모든 ENUM 값은 DDL(001_enums.sql)과 일치해야 한다.
"""
from __future__ import annotations

import enum


class RuleCategory(str, enum.Enum):
    """자료집 4부 구조 카테고리."""
    legal_writing_convention = "legal_writing_convention"  # 1부: 법률 문장 관행
    punctuation = "punctuation"                            # 2부: 문장 부호
    spelling_spacing = "spelling_spacing"                  # 3부: 맞춤법·띄어쓰기
    term_purification = "term_purification"                # 4부: 법률 용어 순화


class RuleScope(str, enum.Enum):
    global_ = "global"
    document = "document"
    section = "section"


class RulePatternKind(str, enum.Enum):
    exact = "exact"
    prefix = "prefix"
    suffix = "suffix"
    regex = "regex"
    contains = "contains"


class RuleActionType(str, enum.Enum):
    replace = "replace"
    flag = "flag"
    suggest = "suggest"


class RuleConfidence(str, enum.Enum):
    high = "high"
    medium = "medium"
    low = "low"


class RuleExampleKind(str, enum.Enum):
    wrong = "wrong"
    correct = "correct"
    context = "context"


class RuleOverrideAction(str, enum.Enum):
    disable = "disable"
    replace = "replace"
    adjust_priority = "adjust_priority"


class RuleAuditChangeKind(str, enum.Enum):
    created = "created"
    updated = "updated"
    deleted = "deleted"
    approved = "approved"
    rejected = "rejected"
    override_applied = "override_applied"
    override_removed = "override_removed"


class IngestJobStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    partial = "partial"
