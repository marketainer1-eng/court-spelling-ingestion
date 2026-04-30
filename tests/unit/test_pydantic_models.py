# tests/unit/test_pydantic_models.py
"""
Pydantic 모델 검증 규칙 단위 테스트.

검증 항목:
- rule_type=replace 이면 right_pattern 필수
- priority 0~10000 범위
- override_action=replace 이면 override_value 필수
- override_action=adjust_priority 이면 override_value 정수 문자열
- 추출 시 auto_apply=False, needs_review=True 강제
- RuleUpdate: auto_apply=True 는 needs_review=False 와 함께만 허용
"""
from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.api.schemas.rule import (
    RuleCreate,
    RuleOverrideCreate,
    RuleSetImportPayload,
    RuleUpdate,
)


# ── RuleCreate ─────────────────────────────────────────────────

class TestRuleCreateValidation:
    def test_replace_rule_requires_right_pattern(self):
        """rule_type=replace 인 경우 right_pattern이 없으면 ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="replace",
                scope="global",
                category="spelling_spacing",
                pattern_kind="exact",
                wrong_pattern="당해",
                right_pattern=None,  # 없음 → 오류
                description="당해 → 해당",
                source_page=42,
            )
        errors = exc_info.value.errors()
        assert any("right_pattern" in str(e) or "replace" in str(e) for e in errors)

    def test_replace_rule_with_right_pattern_ok(self):
        """rule_type=replace + right_pattern 있으면 정상."""
        rule = RuleCreate(
            rule_set_id=uuid.uuid4(),
            rule_type="replace",
            scope="global",
            category="spelling_spacing",
            pattern_kind="exact",
            wrong_pattern="당해",
            right_pattern="해당",
            description="당해 → 해당 (일본식 순화)",
            source_page=42,
        )
        assert rule.wrong_pattern == "당해"
        assert rule.right_pattern == "해당"

    def test_flag_rule_no_right_pattern_ok(self):
        """rule_type=flag 는 right_pattern 없어도 정상."""
        rule = RuleCreate(
            rule_set_id=uuid.uuid4(),
            rule_type="flag",
            scope="global",
            category="spelling_spacing",
            wrong_pattern="이 건",
            right_pattern=None,
            description="이 건 표현 확인 필요",
            source_page=10,
        )
        assert rule.right_pattern is None

    def test_auto_apply_always_false_on_create(self):
        """추출 시 auto_apply는 항상 False로 강제된다."""
        rule = RuleCreate(
            rule_set_id=uuid.uuid4(),
            rule_type="replace",
            category="spelling_spacing",
            wrong_pattern="당해",
            right_pattern="해당",
            description="테스트",
            source_page=1,
            auto_apply=True,  # True로 넣어도 강제 False
        )
        assert rule.auto_apply is False

    def test_needs_review_always_true_on_create(self):
        """추출 시 needs_review는 항상 True로 강제된다."""
        rule = RuleCreate(
            rule_set_id=uuid.uuid4(),
            rule_type="replace",
            category="spelling_spacing",
            wrong_pattern="당해",
            right_pattern="해당",
            description="테스트",
            source_page=1,
            needs_review=False,  # False로 넣어도 강제 True
        )
        assert rule.needs_review is True

    def test_priority_range_valid(self):
        """priority 0~10000 정상."""
        for p in [0, 100, 5000, 10000]:
            rule = RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="flag",
                category="spelling_spacing",
                wrong_pattern="x",
                description="d",
                source_page=1,
                priority=p,
            )
            assert rule.priority == p

    def test_priority_out_of_range(self):
        """priority 범위 초과 시 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="flag",
                category="spelling_spacing",
                wrong_pattern="x",
                description="d",
                source_page=1,
                priority=99999,  # 10000 초과
            )

    def test_priority_negative(self):
        """priority 음수 시 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="flag",
                category="spelling_spacing",
                wrong_pattern="x",
                description="d",
                source_page=1,
                priority=-1,
            )

    def test_source_page_must_be_positive(self):
        """source_page는 1 이상이어야 한다."""
        with pytest.raises(ValidationError):
            RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="flag",
                category="spelling_spacing",
                wrong_pattern="x",
                description="d",
                source_page=0,  # 0 → 오류
            )

    def test_wrong_pattern_cannot_be_empty(self):
        """wrong_pattern은 빈 문자열 불가."""
        with pytest.raises(ValidationError):
            RuleCreate(
                rule_set_id=uuid.uuid4(),
                rule_type="flag",
                category="spelling_spacing",
                wrong_pattern="",
                description="d",
                source_page=1,
            )


# ── RuleUpdate ─────────────────────────────────────────────────

class TestRuleUpdateValidation:
    def test_auto_apply_true_requires_needs_review_false(self):
        """auto_apply=True 는 needs_review=False 와 함께만 허용."""
        with pytest.raises(ValidationError):
            RuleUpdate(
                auto_apply=True,
                needs_review=True,  # True이면 오류
            )

    def test_auto_apply_true_with_needs_review_false_ok(self):
        """auto_apply=True + needs_review=False 는 정상."""
        update = RuleUpdate(
            auto_apply=True,
            needs_review=False,
        )
        assert update.auto_apply is True
        assert update.needs_review is False

    def test_partial_update_ok(self):
        """일부 필드만 업데이트 정상."""
        update = RuleUpdate(description="수정된 설명")
        assert update.description == "수정된 설명"
        assert update.auto_apply is None


# ── RuleOverrideCreate ─────────────────────────────────────────

class TestRuleOverrideValidation:
    def test_override_replace_requires_value(self):
        """override_action=replace 이면 override_value 필수."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action="replace",
                override_value=None,  # 없음 → 오류
                reason="테스트",
            )

    def test_override_replace_with_value_ok(self):
        """override_action=replace + override_value 정상."""
        o = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action="replace",
            override_value="새 패턴",
            reason="테스트",
        )
        assert o.override_value == "새 패턴"

    def test_override_adjust_priority_requires_int_value(self):
        """override_action=adjust_priority 이면 override_value 정수 문자열."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action="adjust_priority",
                override_value="not_int",  # 비정수 → 오류
                reason="테스트",
            )

    def test_override_adjust_priority_out_of_range(self):
        """adjust_priority: 0~10000 초과 시 오류."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action="adjust_priority",
                override_value="99999",  # 범위 초과
                reason="테스트",
            )

    def test_override_adjust_priority_valid(self):
        """adjust_priority: 유효 정수 정상."""
        o = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action="adjust_priority",
            override_value="500",
            reason="테스트",
        )
        assert o.override_value == "500"

    def test_override_disable_no_value_ok(self):
        """override_action=disable 은 override_value 없어도 정상."""
        o = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action="disable",
            override_value=None,
            reason="비활성화 테스트",
        )
        assert o.override_action.value == "disable"

    def test_reason_required(self):
        """reason은 필수."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action="disable",
                reason="",  # 빈 문자열 → 오류
            )


# ── RuleSetImportPayload ───────────────────────────────────────

class TestRuleSetImportPayload:
    def test_all_rules_must_have_source_page(self):
        """모든 룰은 source_page > 0 이어야 한다."""
        with pytest.raises(ValidationError):
            RuleSetImportPayload(
                rule_set={
                    "ingest_job_id": str(uuid.uuid4()),
                    "name": "테스트",
                    "category": "spelling_spacing",
                    "source_part": 3,
                },
                rules=[
                    {
                        "rule_set_id": str(uuid.uuid4()),
                        "rule_type": "flag",
                        "category": "spelling_spacing",
                        "wrong_pattern": "x",
                        "description": "d",
                        "source_page": 0,  # 0 → 오류
                    }
                ],
            )
