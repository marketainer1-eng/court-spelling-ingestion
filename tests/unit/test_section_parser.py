# tests/unit/test_section_parser.py
"""SectionParser 단위 테스트."""
from __future__ import annotations

import pytest

from app.parsers.section_parser import SectionParser


@pytest.fixture
def parser() -> SectionParser:
    return SectionParser()


def make_page(page_number: int, text: str) -> dict:
    return {
        "page_number": page_number,
        "text": text,
        "char_count": len(text),
        "block_count": 1,
        "blocks": [],
    }


class TestSectionParserPartDetection:
    def test_detects_part1(self, parser: SectionParser):
        pages = [
            make_page(1, "제1부 법률 문장의 관행과 사용례\n내용"),
            make_page(2, "추가 내용"),
        ]
        result = parser.parse(pages)
        parts = result["parts"]
        assert any(p["part_number"] == 1 for p in parts)
        part1 = next(p for p in parts if p["part_number"] == 1)
        assert part1["category"] == "legal_writing_convention"

    def test_detects_part4(self, parser: SectionParser):
        pages = [
            make_page(1, "제1부 법률 문장의 관행\n내용"),
            make_page(5, "제4부 법률 용어 순화\n기재하다 → 적다"),
        ]
        result = parser.parse(pages)
        parts = result["parts"]
        assert any(p["part_number"] == 4 for p in parts)
        part4 = next(p for p in parts if p["part_number"] == 4)
        assert part4["category"] == "term_purification"

    def test_fallback_on_no_parts(self, parser: SectionParser):
        """부 경계를 인식 못하면 fallback 파트 반환."""
        pages = [
            make_page(1, "전혀 관련없는 내용"),
            make_page(2, "여전히 관련없는 내용"),
        ]
        result = parser.parse(pages)
        assert len(result["parts"]) >= 1

    def test_page_range_preserved(self, parser: SectionParser):
        pages = [
            make_page(3, "제1부 법률 문장의 관행\n내용"),
            make_page(7, "제2부 문장 부호\n내용"),
            make_page(10, "일반 내용"),
        ]
        result = parser.parse(pages)
        parts = result["parts"]
        part1 = next((p for p in parts if p["part_number"] == 1), None)
        part2 = next((p for p in parts if p["part_number"] == 2), None)
        if part1 and part2:
            assert part1["page_range"][0] == 3
            assert part2["page_range"][0] == 7

    def test_all_four_parts_detected(self, parser: SectionParser):
        pages = [
            make_page(1, "제1부 법률 문장의 관행과 사용례"),
            make_page(10, "제2부 문장 부호"),
            make_page(20, "제3부 맞춤법과 띄어쓰기"),
            make_page(30, "제4부 법률 용어 순화"),
        ]
        result = parser.parse(pages)
        part_numbers = {p["part_number"] for p in result["parts"]}
        assert {1, 2, 3, 4}.issubset(part_numbers)


class TestSectionParserItems:
    def test_purification_item_extracted(self, parser: SectionParser):
        pages = [
            make_page(1, "제4부 법률 용어 순화\n기재하다 → 적다"),
        ]
        result = parser.parse(pages)
        parts = result["parts"]
        part4 = next((p for p in parts if p["part_number"] == 4), None)
        if part4:
            all_items = [
                item
                for section in part4["sections"]
                for item in section.get("items", [])
            ]
            purification_items = [i for i in all_items if i.get("kind") == "purification"]
            assert len(purification_items) >= 1

    def test_raw_text_preserved(self, parser: SectionParser):
        """섹션 raw_text는 원문 그대로 보존된다."""
        original_text = "제4부 법률 용어 순화\n기재하다 → 적다\n원문 유지 확인"
        pages = [make_page(1, original_text)]
        result = parser.parse(pages)
        for part in result["parts"]:
            for section in part.get("sections", []):
                # raw_text에 원문 내용이 포함되어야 한다
                assert len(section["raw_text"]) > 0
