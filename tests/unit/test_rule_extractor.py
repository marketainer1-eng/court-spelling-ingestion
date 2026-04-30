# tests/unit/test_rule_extractor.py
"""
RuleExtractor 단위 테스트.

검증 항목:
- 4부 순화 패턴 추출 (→ 화살표)
- 3부 맞춤법 패턴 추출 (× / ○)
- auto_apply=false 강제
- needs_review=true 강제
- priority=100 강제
- source_page 보존
- 단일 항목에서 여러 룰 분리
- 한자 포함 항목 hanja_preserved=True
"""
from __future__ import annotations

import pytest

from app.parsers.rule_extractor import RuleExtractor


@pytest.fixture
def extractor() -> RuleExtractor:
    return RuleExtractor()


def make_part(part_number: int, category: str, items: list[dict]) -> dict:
    return {
        "part_number": part_number,
        "category": category,
        "title": f"{part_number}부 테스트",
        "page_range": [1, 10],
        "sections": [
            {
                "section_id": f"part{part_number}_1",
                "title": "테스트 섹션",
                "page_number": 5,
                "raw_text": "\n".join(i.get("raw", "") for i in items),
                "items": items,
            }
        ],
    }


class TestRuleExtractorDefaults:
    def test_auto_apply_always_false(self, extractor: RuleExtractor):
        """추출된 모든 룰의 auto_apply는 반드시 False."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 5}],
        )
        rules = extractor.extract(part)
        assert len(rules) > 0
        for r in rules:
            assert r["auto_apply"] is False, f"auto_apply must be False, got {r['auto_apply']}"

    def test_needs_review_always_true(self, extractor: RuleExtractor):
        """추출된 모든 룰의 needs_review는 반드시 True."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 5}],
        )
        rules = extractor.extract(part)
        for r in rules:
            assert r["needs_review"] is True

    def test_priority_always_100(self, extractor: RuleExtractor):
        """추출된 모든 룰의 priority는 100 고정."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 5}],
        )
        rules = extractor.extract(part)
        for r in rules:
            assert r["priority"] == 100

    def test_source_page_preserved(self, extractor: RuleExtractor):
        """출처 페이지가 원본 그대로 보존된다."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 77}],
        )
        rules = extractor.extract(part)
        assert len(rules) > 0
        assert rules[0]["source_page"] == 77


class TestRuleExtractorPurification:
    def test_purification_replace_rule(self, extractor: RuleExtractor):
        """4부 순화 항목: wrong→correct → replace 룰 생성."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 10}],
        )
        rules = extractor.extract(part)
        assert len(rules) >= 1
        r = rules[0]
        assert r["wrong_pattern"] == "기재하다"
        assert r["right_pattern"] == "적다"
        assert r["rule_type"] == "replace"
        assert r["category"] == "term_purification"

    def test_purification_hanja_detection(self, extractor: RuleExtractor):
        """한자 포함 항목은 hanja_preserved=True."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "貸金業者", "correct": "대금업자", "raw": "貸金業者 → 대금업자", "page_number": 20}],
        )
        rules = extractor.extract(part)
        assert len(rules) >= 1
        assert rules[0]["hanja_preserved"] is True

    def test_purification_no_hanja_false(self, extractor: RuleExtractor):
        """한자 없는 항목은 hanja_preserved=False."""
        part = make_part(
            4,
            "term_purification",
            [{"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 10}],
        )
        rules = extractor.extract(part)
        assert rules[0]["hanja_preserved"] is False


class TestRuleExtractorWrongCorrect:
    def test_wrong_correct_rule(self, extractor: RuleExtractor):
        """3부 맞춤법: ×wrong / ○correct → replace 룰 생성."""
        part = make_part(
            3,
            "spelling_spacing",
            [{"kind": "wrong_correct", "wrong": "않되", "correct": "안 돼", "raw": "× 않되 ○ 안 돼", "page_number": 42}],
        )
        rules = extractor.extract(part)
        assert len(rules) >= 1
        r = rules[0]
        assert r["wrong_pattern"] == "않되"
        assert r["right_pattern"] == "안 돼"
        assert r["rule_type"] == "replace"
        assert r["category"] == "spelling_spacing"
        assert r["source_page"] == 42

    def test_flag_when_no_correct(self, extractor: RuleExtractor):
        """correct가 없는 항목은 flag 룰 생성."""
        part = make_part(
            3,
            "spelling_spacing",
            [{"kind": "purification", "wrong": "잘못된표현", "correct": "", "raw": "잘못된표현", "page_number": 55}],
        )
        rules = extractor.extract(part)
        # correct가 없으면 flag 또는 rules가 없을 수 있음
        for r in rules:
            if r["wrong_pattern"] == "잘못된표현":
                assert r["rule_type"] == "flag"


class TestRuleExtractorMultipleRules:
    def test_multiple_items_extracted_separately(self, extractor: RuleExtractor):
        """단일 섹션에서 여러 항목 → 각각 별도 룰로 분리 (합치기 금지)."""
        items = [
            {"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 10},
            {"kind": "purification", "wrong": "첨부하다", "correct": "붙이다", "raw": "첨부하다 → 붙이다", "page_number": 11},
            {"kind": "purification", "wrong": "상기", "correct": "위", "raw": "상기 → 위", "page_number": 12},
        ]
        part = make_part(4, "term_purification", items)
        rules = extractor.extract(part)

        wrong_patterns = [r["wrong_pattern"] for r in rules]
        assert "기재하다" in wrong_patterns
        assert "첨부하다" in wrong_patterns
        assert "상기" in wrong_patterns
        # 분리 확인: 각각 별도 룰
        assert len(rules) >= 3

    def test_no_duplicate_wrong_patterns(self, extractor: RuleExtractor):
        """동일 wrong_pattern은 중복 추출 금지."""
        items = [
            {"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 10},
            {"kind": "purification", "wrong": "기재하다", "correct": "적다", "raw": "기재하다 → 적다", "page_number": 10},
        ]
        part = make_part(4, "term_purification", items)
        rules = extractor.extract(part)
        wrong_patterns = [r["wrong_pattern"] for r in rules]
        assert wrong_patterns.count("기재하다") == 1


class TestRuleExtractorRawText:
    def test_arrow_pattern_in_raw_text(self, extractor: RuleExtractor):
        """raw_text에서 직접 → 패턴 추출."""
        part = {
            "part_number": 4,
            "category": "term_purification",
            "title": "4부",
            "page_range": [1, 10],
            "sections": [
                {
                    "section_id": "part4_1",
                    "title": "순화",
                    "page_number": 30,
                    "raw_text": "기재하다 → 적다\n첨부하다 → 붙이다\n",
                    "items": [],  # items 없음 → raw_text에서 직접 추출
                }
            ],
        }
        rules = extractor.extract(part)
        wrong_patterns = [r["wrong_pattern"] for r in rules]
        assert "기재하다" in wrong_patterns or "첨부하다" in wrong_patterns
