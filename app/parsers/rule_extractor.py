# app/parsers/rule_extractor.py
"""
룰 후보 추출기 (deterministic).

원칙:
  - LLM 사용 금지
  - 출처 페이지 없는 룰 생성 금지
  - auto_apply=false, needs_review=true 강제
  - priority 기본값 100 (추출 단계에서 변경 금지)
  - 단일 항목에서 여러 룰 추출 시 분리 (합치기 금지)
  - 한자 보존 필요 항목은 hanja_preserved=True 표시
  - 원문 그대로 보존 (임의 의역/요약 금지)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# 한자 포함 여부 감지 패턴
HANJA_PATTERN = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")

# 4부 순화 항목 패턴
PURIFICATION_PATTERNS = [
    # X → Y
    re.compile(r"^(.+?)\s*[→⟶➡▶]\s*(.+)$"),
    # X ⟹ Y
    re.compile(r"^(.+?)\s*⟹\s*(.+)$"),
]

# ×(틀린) / ○(맞는) 패턴
WRONG_CORRECT_PATTERNS = [
    re.compile(r"[×✗✕x]\s*[「『]?(.+?)[」』]?\s*[→]\s*[○✓✔]\s*[「『]?(.+?)[」』]?$"),
    re.compile(r"[×✗✕]\s*(.+?)\s+[○✓✔]\s*(.+)$"),
]

# 괄호 안 올바른 표현 패턴: 틀린표현(올바른표현)
PAREN_CORRECT_PATTERN = re.compile(r"^(.+?)\(([^)]+)\)$")

# 맞춤법/띄어쓰기 설명 패턴
SPELLING_DESC_PATTERN = re.compile(
    r"['\"「『](.+?)['\"」』]\s*[이가은는]\s*(?:맞|올바|바른|정확)",
    re.DOTALL,
)

# 문장부호 패턴
PUNCTUATION_DESC_PATTERN = re.compile(
    r"['\"「『](.+?)['\"」』]\s*(?:사용|쓰|표기|표시|붙|쓰지)",
    re.DOTALL,
)


@dataclass
class RuleCandidate:
    """추출된 룰 후보 (Pydantic 검증 전 단계)."""
    wrong_pattern: str
    right_pattern: str | None
    description: str
    rationale: str | None
    source_page: int
    source_section: str | None
    source_item_id: str | None
    category: str
    rule_type: str           # replace | flag | suggest
    pattern_kind: str        # exact | contains | regex
    confidence: str          # high | medium | low
    hanja_preserved: bool
    auto_apply: bool = False  # 항상 false
    needs_review: bool = True # 항상 true
    priority: int = 100       # 항상 100
    examples: list[dict] = field(default_factory=list)
    exceptions: list[dict] = field(default_factory=list)
    synonyms: list[dict] = field(default_factory=list)


class RuleExtractor:
    """자료집 구조화 결과에서 룰 후보를 deterministic하게 추출한다."""

    def extract(self, part_data: dict) -> list[dict]:
        """
        단일 Part 데이터에서 룰 후보 목록을 추출한다.

        Args:
            part_data: SectionParser.parse() 결과의 단일 part dict

        Returns:
            list of rule candidate dict (auto_apply=false, needs_review=true 보장)
        """
        candidates: list[RuleCandidate] = []
        category = part_data.get("category", "unknown")
        part_number = part_data.get("part_number", 0)

        for section in part_data.get("sections", []):
            section_candidates = self._extract_from_section(
                section=section,
                category=category,
                part_number=part_number,
            )
            candidates.extend(section_candidates)

        # dict 변환 및 강제값 적용
        result = []
        for c in candidates:
            d = {
                "wrong_pattern": c.wrong_pattern,
                "right_pattern": c.right_pattern,
                "description": c.description,
                "rationale": c.rationale,
                "source_page": c.source_page,
                "source_section": c.source_section,
                "source_item_id": c.source_item_id,
                "category": c.category,
                "rule_type": c.rule_type,
                "pattern_kind": c.pattern_kind,
                "confidence": c.confidence,
                "hanja_preserved": c.hanja_preserved,
                "auto_apply": False,    # 강제
                "needs_review": True,   # 강제
                "priority": 100,        # 강제
                "examples": c.examples,
                "exceptions": c.exceptions,
                "synonyms": c.synonyms,
            }
            result.append(d)

        return result

    def _extract_from_section(
        self,
        section: dict,
        category: str,
        part_number: int,
    ) -> list[RuleCandidate]:
        """섹션 단위 룰 추출. 단일 항목에서 여러 룰 발생 시 분리."""
        candidates: list[RuleCandidate] = []
        page_number = section.get("page_number", 1)
        section_id = section.get("section_id", "")
        raw_text = section.get("raw_text", "")

        # 1. 항목(item) 단위 처리 (SectionParser가 사전 추출한 항목)
        for item in section.get("items", []):
            extracted = self._extract_from_item(
                item=item,
                category=category,
                section_id=section_id,
            )
            candidates.extend(extracted)

        # 2. raw_text 직접 패턴 매칭 (항목 추출이 없거나 보완)
        line_candidates = self._extract_from_raw_text(
            raw_text=raw_text,
            page_number=page_number,
            category=category,
            section_id=section_id,
            part_number=part_number,
        )
        # 중복 제거 (wrong_pattern 기준) – items와 raw_text 양쪽에서 같은 패턴이 올 수 있음
        existing_wrongs = {c.wrong_pattern for c in candidates}
        for lc in line_candidates:
            if lc.wrong_pattern not in existing_wrongs:
                candidates.append(lc)
                existing_wrongs.add(lc.wrong_pattern)

        # 같은 섹션 내 items 간 중복도 제거
        seen: set[str] = set()
        deduped: list[RuleCandidate] = []
        for c in candidates:
            if c.wrong_pattern not in seen:
                seen.add(c.wrong_pattern)
                deduped.append(c)
        candidates = deduped

        return candidates

    def _extract_from_item(
        self,
        item: dict,
        category: str,
        section_id: str,
    ) -> list[RuleCandidate]:
        """SectionParser 추출 항목에서 룰 생성."""
        candidates: list[RuleCandidate] = []
        page_number = item.get("page_number", 1)
        raw = item.get("raw", "")
        kind = item.get("kind", "")

        wrong = item.get("wrong", "").strip()
        correct = item.get("correct", "").strip()

        if not wrong or page_number <= 0:
            return candidates

        has_hanja = bool(HANJA_PATTERN.search(wrong) or HANJA_PATTERN.search(correct))

        if kind == "purification":
            # 4부 순화: wrong→correct (replace)
            c = RuleCandidate(
                wrong_pattern=wrong,
                right_pattern=correct if correct else None,
                description=f"'{wrong}'은(는) '{correct}'으로 순화하여 사용한다." if correct else f"'{wrong}' 사용을 피한다.",
                rationale=raw,  # 원문 그대로 보존
                source_page=page_number,
                source_section=section_id,
                source_item_id=None,
                category=category,
                rule_type="replace" if correct else "flag",
                pattern_kind="exact",
                confidence="high" if correct else "medium",
                hanja_preserved=has_hanja,
            )
            candidates.append(c)

        elif kind == "wrong_correct":
            # 3부 맞춤법: ×wrong / ○correct
            c = RuleCandidate(
                wrong_pattern=wrong,
                right_pattern=correct if correct else None,
                description=f"'{wrong}'은(는) '{correct}'이 올바른 표기이다." if correct else f"'{wrong}'은(는) 잘못된 표기이다.",
                rationale=raw,
                source_page=page_number,
                source_section=section_id,
                source_item_id=None,
                category=category,
                rule_type="replace" if correct else "flag",
                pattern_kind="exact",
                confidence="high",
                hanja_preserved=has_hanja,
            )
            candidates.append(c)

        return candidates

    def _extract_from_raw_text(
        self,
        raw_text: str,
        page_number: int,
        category: str,
        section_id: str,
        part_number: int,
    ) -> list[RuleCandidate]:
        """원문 텍스트에서 직접 패턴 매칭으로 룰 후보 추출."""
        candidates: list[RuleCandidate] = []

        for line in raw_text.split("\n"):
            line = line.strip()
            if not line or len(line) < 3:
                continue

            # 4부: 순화 패턴
            if part_number == 4:
                for pat in PURIFICATION_PATTERNS:
                    m = pat.match(line)
                    if m:
                        wrong = m.group(1).strip()
                        correct = m.group(2).strip()
                        if wrong and len(wrong) <= 50:
                            has_hanja = bool(
                                HANJA_PATTERN.search(wrong)
                                or HANJA_PATTERN.search(correct)
                            )
                            candidates.append(RuleCandidate(
                                wrong_pattern=wrong,
                                right_pattern=correct,
                                description=f"'{wrong}'은(는) '{correct}'으로 순화하여 사용한다.",
                                rationale=line,
                                source_page=page_number,
                                source_section=section_id,
                                source_item_id=None,
                                category=category,
                                rule_type="replace",
                                pattern_kind="exact",
                                confidence="high",
                                hanja_preserved=has_hanja,
                            ))
                        break  # 패턴 하나만 매칭

            # 3부: ×/○ 패턴
            for pat in WRONG_CORRECT_PATTERNS:
                m = pat.match(line)
                if m:
                    wrong = m.group(1).strip()
                    correct = m.group(2).strip()
                    if wrong and len(wrong) <= 50:
                        has_hanja = bool(HANJA_PATTERN.search(wrong))
                        candidates.append(RuleCandidate(
                            wrong_pattern=wrong,
                            right_pattern=correct if correct else None,
                            description=f"'{wrong}'은(는) '{correct}'이 올바른 표기이다.",
                            rationale=line,
                            source_page=page_number,
                            source_section=section_id,
                            source_item_id=None,
                            category=category,
                            rule_type="replace" if correct else "flag",
                            pattern_kind="exact",
                            confidence="high",
                            hanja_preserved=has_hanja,
                        ))
                    break

        return candidates
