# app/parsers/section_parser.py
"""
법원 맞춤법 자료집 4부 구조 인식 및 섹션 분리 파서.

자료집 구조:
  1부: 법률 문장의 관행과 사용례  → legal_writing_convention
  2부: 문장 부호                  → punctuation
  3부: 맞춤법과 띄어쓰기         → spelling_spacing
  4부: 법률 용어 순화            → term_purification

원칙:
  - 원문 텍스트 충실도 우선 (임의 전처리/요약 금지)
  - 부 경계 인식은 deterministic 키워드 매칭
  - 페이지 번호 보존 필수
"""
from __future__ import annotations

import re

# 4부 구조 헤더 패턴 (자료집 실제 목차 기준)
PART_PATTERNS: list[dict] = [
    {
        "part_number": 1,
        "category": "legal_writing_convention",
        "title": "법률 문장의 관행과 사용례",
        "patterns": [
            re.compile(r"제?\s*1\s*부[\s\.\:\：]"),
            re.compile(r"1부[\s\.\:\：]"),
            re.compile(r"법률\s*문장의\s*관행"),
            re.compile(r"법원에서\s*작성하는\s*법률\s*문장"),
        ],
    },
    {
        "part_number": 2,
        "category": "punctuation",
        "title": "문장 부호",
        "patterns": [
            re.compile(r"제?\s*2\s*부[\s\.\:\：]"),
            re.compile(r"2부[\s\.\:\：]"),
            re.compile(r"문장\s*부호"),
            re.compile(r"법률\s*문장을\s*작성할\s*때\s*주의"),
        ],
    },
    {
        "part_number": 3,
        "category": "spelling_spacing",
        "title": "맞춤법과 띄어쓰기",
        "patterns": [
            re.compile(r"제?\s*3\s*부[\s\.\:\：]"),
            re.compile(r"3부[\s\.\:\：]"),
            re.compile(r"맞춤법과\s*띄어쓰기"),
            re.compile(r"혼동하기\s*쉬운\s*맞춤법"),
        ],
    },
    {
        "part_number": 4,
        "category": "term_purification",
        "title": "법률 용어 순화",
        "patterns": [
            re.compile(r"제?\s*4\s*부[\s\.\:\：]"),
            re.compile(r"4부[\s\.\:\：]"),
            re.compile(r"법률\s*용어\s*순화"),
            re.compile(r"한문\s*투의\s*문어체"),
        ],
    },
]

# 섹션(항목) 패턴: 숫자 + 점 + 텍스트
SECTION_PATTERN = re.compile(
    r"^(\d+)\.\s+(.+)$", re.MULTILINE
)

# 순화 항목 패턴: "X → Y" 또는 "X ⟶ Y" 형태 (4부)
PURIFICATION_ARROW_PATTERN = re.compile(
    r"(.+?)\s*[→⟶➡▶]\s*(.+)"
)

# 올바른/틀린 예 구분 패턴
WRONG_CORRECT_PATTERN = re.compile(
    r"[×✗✕]\s*(.+?)\s*[○✓✔]\s*(.+)", re.DOTALL
)


class SectionParser:
    """자료집 4부 구조 인식 및 섹션 분리."""

    def parse(self, pages: list[dict]) -> dict:
        """
        페이지 목록에서 4부 구조를 인식하고 섹션을 분리한다.

        Args:
            pages: PDFParser.extract_pages() 결과 (page_number 1-based)

        Returns:
            {
                "parts": [
                    {
                        "part_number": int,
                        "category": str,
                        "title": str,
                        "page_range": [start, end],
                        "sections": [
                            {
                                "section_id": str,
                                "title": str,
                                "page_number": int,
                                "raw_text": str,   # 원문 그대로
                                "items": [...]
                            }
                        ]
                    }
                ]
            }
        """
        # 1. 부 경계 탐지 (deterministic)
        part_boundaries = self._detect_part_boundaries(pages)

        # 2. 각 부별 페이지 범위 지정
        parts: list[dict] = []
        for i, boundary in enumerate(part_boundaries):
            part_def = PART_PATTERNS[boundary["part_number"] - 1]
            start_page = boundary["page_number"]
            end_page = (
                part_boundaries[i + 1]["page_number"] - 1
                if i + 1 < len(part_boundaries)
                else pages[-1]["page_number"]
            )

            part_pages = [
                p for p in pages
                if start_page <= p["page_number"] <= end_page
            ]

            sections = self._extract_sections(part_pages, part_def["part_number"])

            parts.append({
                "part_number": part_def["part_number"],
                "category": part_def["category"],
                "title": part_def["title"],
                "page_range": [start_page, end_page],
                "sections": sections,
            })

        # 부가 하나도 감지되지 않은 경우: 전체를 미분류로 처리
        if not parts:
            parts = self._fallback_parse(pages)

        return {"parts": parts}

    def _detect_part_boundaries(self, pages: list[dict]) -> list[dict]:
        """각 부의 시작 페이지를 탐지한다."""
        boundaries: list[dict] = []
        detected_parts: set[int] = set()

        for page in pages:
            text = page["text"]
            for part_def in PART_PATTERNS:
                part_num = part_def["part_number"]
                if part_num in detected_parts:
                    continue
                for pattern in part_def["patterns"]:
                    if pattern.search(text):
                        boundaries.append({
                            "part_number": part_num,
                            "page_number": page["page_number"],
                        })
                        detected_parts.add(part_num)
                        break

        # 부 번호 순서대로 정렬
        boundaries.sort(key=lambda x: x["part_number"])
        return boundaries

    def _extract_sections(
        self, part_pages: list[dict], part_number: int
    ) -> list[dict]:
        """
        부 내 섹션(항목) 추출.
        각 섹션은 원문 텍스트 그대로 보존한다.
        """
        sections: list[dict] = []
        current_section: dict | None = None

        for page in part_pages:
            text = page["text"]
            page_number = page["page_number"]
            lines = text.split("\n")

            for line in lines:
                line_stripped = line.strip()
                if not line_stripped:
                    continue

                # 섹션 헤더 감지 (번호. 제목 형태)
                m = SECTION_PATTERN.match(line_stripped)
                if m and len(line_stripped) < 100:
                    if current_section is not None:
                        sections.append(current_section)
                    current_section = {
                        "section_id": f"part{part_number}_{m.group(1)}",
                        "title": line_stripped,
                        "page_number": page_number,
                        "raw_text": line_stripped + "\n",  # 원문 시작
                        "items": [],
                    }
                else:
                    if current_section is None:
                        # 섹션 헤더 없이 본문이 시작되는 경우 기본 섹션 생성
                        current_section = {
                            "section_id": f"part{part_number}_0",
                            "title": "(섹션 헤더 없음)",
                            "page_number": page_number,
                            "raw_text": "",
                            "items": [],
                        }
                    current_section["raw_text"] += line + "\n"
                    # 항목 추출 (원문 그대로)
                    items = self._extract_items(line_stripped, page_number, part_number)
                    current_section["items"].extend(items)

        if current_section is not None:
            sections.append(current_section)

        return sections

    def _extract_items(
        self, line: str, page_number: int, part_number: int
    ) -> list[dict]:
        """
        한 줄에서 룰 추출 가능한 항목 식별.
        원문 그대로 보존. 임의 변환 금지.
        """
        items: list[dict] = []

        # 4부: 순화 항목 (X → Y)
        if part_number == 4:
            m = PURIFICATION_ARROW_PATTERN.match(line)
            if m:
                items.append({
                    "kind": "purification",
                    "wrong": m.group(1).strip(),
                    "correct": m.group(2).strip(),
                    "raw": line,
                    "page_number": page_number,
                })

        # 3부: 틀린 예 / 맞는 예
        m2 = WRONG_CORRECT_PATTERN.match(line)
        if m2:
            items.append({
                "kind": "wrong_correct",
                "wrong": m2.group(1).strip(),
                "correct": m2.group(2).strip(),
                "raw": line,
                "page_number": page_number,
            })

        return items

    def _fallback_parse(self, pages: list[dict]) -> list[dict]:
        """부 경계를 감지하지 못한 경우 전체를 단일 미분류 파트로 반환."""
        return [
            {
                "part_number": 0,
                "category": "unknown",
                "title": "미분류 (부 경계 감지 실패)",
                "page_range": [pages[0]["page_number"], pages[-1]["page_number"]],
                "sections": [
                    {
                        "section_id": "fallback_0",
                        "title": "전체 텍스트",
                        "page_number": pages[0]["page_number"],
                        "raw_text": "\n".join(p["text"] for p in pages),
                        "items": [],
                    }
                ],
            }
        ]
