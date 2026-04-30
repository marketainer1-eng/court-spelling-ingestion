# tests/unit/test_pydantic_schemas.py
"""
Pydantic 모델 검증 단위 테스트.

검증 항목:
- rule_type=replace 이면 right_pattern 필수
- priority 0~10000
- auto_apply 강제값 false
- needs_review 강제값 true
- override_action 별 필수 필드
- source_page > 0 강제
"""
from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.api.schemas.enums import (
    RuleActionType,
    RuleCategory,
    RuleConfidence,
    RuleOverrideAction,
    RulePatternKind,
    RuleScope,
)
from app.api.schemas.rule import (
    RuleCreate,
    RuleOverrideCreate,
    RuleUpdate,
    RuleSetCreate,
)

# ── 공통 픽스처 ───────────────────────────────────────────────

VALID_RULE_SET_ID = uuid.uuid4()


def make_rule_create(**overrides) -> dict:
    base = {
        "rule_set_id": str(VALID_RULE_SET_ID),
        "rule_type": "replace",
        "scope": "global",
        "category": "spelling_spacing",
        "pattern_kind": "exact",
        "wrong_pattern": "안되",
        "right_pattern": "안 돼",
        "description": "'안되'는 '안 돼'로 띄어 써야 한다.",
        "source_page": 42,
        "priority": 100,
        "confidence": "high",
    }
    base.update(overrides)
    return base


# ── RuleCreate 검증 테스트 ─────────────────────────────────────

class TestRuleCreate:
    def test_valid_replace_rule(self):
        """replace 타입 + right_pattern 있음 → 정상."""
        rule = RuleCreate.model_validate(make_rule_create())
        assert rule.wrong_pattern == "안되"
        assert rule.right_pattern == "안 돼"
        assert rule.auto_apply is False
        assert rule.needs_review is True
        assert rule.priority == 100

    def test_replace_without_right_pattern_raises(self):
        """replace 타입인데 right_pattern 없으면 ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            RuleCreate.model_validate(
                make_rule_create(rule_type="replace", right_pattern=None)
            )
        errors = exc_info.value.errors()
        assert any("right_pattern" in str(e) or "replace" in str(e) for e in errors)

    def test_flag_rule_without_right_pattern_ok(self):
        """flag 타입은 right_pattern 없어도 정상."""
        rule = RuleCreate.model_validate(
            make_rule_create(rule_type="flag", right_pattern=None)
        )
        assert rule.rule_type == RuleActionType.flag
        assert rule.right_pattern is None

    def test_auto_apply_always_false(self):
        """auto_apply=True를 명시해도 False로 강제된다."""
        rule = RuleCreate.model_validate(
            make_rule_create(auto_apply=True)
        )
        assert rule.auto_apply is False  # 강제값

    def test_needs_review_always_true(self):
        """needs_review=False를 명시해도 True로 강제된다."""
        rule = RuleCreate.model_validate(
            make_rule_create(needs_review=False)
        )
        assert rule.needs_review is True  # 강제값

    def test_priority_upper_bound(self):
        """priority > 10000이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(priority=10001))

    def test_priority_lower_bound(self):
        """priority < 0이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(priority=-1))

    def test_priority_boundary_values(self):
        """priority 0과 10000은 허용된다."""
        rule_min = RuleCreate.model_validate(make_rule_create(priority=0))
        rule_max = RuleCreate.model_validate(make_rule_create(priority=10000))
        assert rule_min.priority == 0
        assert rule_max.priority == 10000

    def test_source_page_must_be_positive(self):
        """source_page <= 0이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(source_page=0))
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(source_page=-1))

    def test_empty_wrong_pattern_raises(self):
        """wrong_pattern이 빈 문자열이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(wrong_pattern=""))

    def test_all_categories_accepted(self):
        """4부 구조 모든 카테고리 값 허용."""
        for cat in ["legal_writing_convention", "punctuation", "spelling_spacing", "term_purification"]:
            rule = RuleCreate.model_validate(make_rule_create(category=cat))
            assert rule.category.value == cat

    def test_invalid_category_raises(self):
        """정의되지 않은 카테고리는 ValidationError."""
        with pytest.raises(ValidationError):
            RuleCreate.model_validate(make_rule_create(category="unknown_category"))


# ── RuleUpdate 검증 테스트 ─────────────────────────────────────

class TestRuleUpdate:
    def test_auto_apply_true_requires_needs_review_false(self):
        """auto_apply=True 설정 시 needs_review=False도 함께 지정해야 한다."""
        with pytest.raises(ValidationError) as exc_info:
            RuleUpdate(auto_apply=True, needs_review=None)
        assert "needs_review" in str(exc_info.value) or "auto_apply" in str(exc_info.value)

    def test_auto_apply_true_with_needs_review_false_ok(self):
        """감수 완료 후 auto_apply=True + needs_review=False는 허용."""
        update = RuleUpdate(auto_apply=True, needs_review=False)
        assert update.auto_apply is True
        assert update.needs_review is False

    def test_partial_update_ok(self):
        """일부 필드만 업데이트 가능."""
        update = RuleUpdate(description="수정된 설명")
        assert update.description == "수정된 설명"
        assert update.auto_apply is None

    def test_invalid_priority_in_update(self):
        """업데이트 시에도 priority 0~10000 범위 검증."""
        with pytest.raises(ValidationError):
            RuleUpdate(priority=99999)


# ── RuleOverrideCreate 검증 테스트 ────────────────────────────

class TestRuleOverrideCreate:
    def test_disable_override_no_value_needed(self):
        """disable override는 override_value 불필요."""
        override = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action=RuleOverrideAction.disable,
            reason="테스트 비활성화",
        )
        assert override.override_action == RuleOverrideAction.disable

    def test_replace_override_requires_value(self):
        """replace override는 override_value(대체 패턴) 필수."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action=RuleOverrideAction.replace,
                override_value=None,
                reason="대체 없이 replace 불가",
            )

    def test_replace_override_with_value_ok(self):
        """replace override에 override_value 있으면 정상."""
        override = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action=RuleOverrideAction.replace,
            override_value="새 패턴",
            reason="패턴 교체",
        )
        assert override.override_value == "새 패턴"

    def test_adjust_priority_requires_integer_value(self):
        """adjust_priority는 override_value가 정수 문자열이어야 한다."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action=RuleOverrideAction.adjust_priority,
                override_value="not_a_number",
                reason="잘못된 우선순위",
            )

    def test_adjust_priority_with_valid_integer(self):
        """adjust_priority에 유효한 정수 문자열이면 정상."""
        override = RuleOverrideCreate(
            rule_id=uuid.uuid4(),
            override_action=RuleOverrideAction.adjust_priority,
            override_value="200",
            reason="우선순위 조정",
        )
        assert override.override_value == "200"

    def test_adjust_priority_out_of_range(self):
        """adjust_priority에 0~10000 범위 밖 정수이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action=RuleOverrideAction.adjust_priority,
                override_value="99999",
                reason="범위 초과",
            )

    def test_empty_reason_raises(self):
        """reason이 빈 문자열이면 ValidationError."""
        with pytest.raises(ValidationError):
            RuleOverrideCreate(
                rule_id=uuid.uuid4(),
                override_action=RuleOverrideAction.disable,
                reason="",
            )
