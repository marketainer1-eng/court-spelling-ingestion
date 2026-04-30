# tests/unit/test_pdf_parser.py
"""
PDFParser 단위 테스트.

테스트 대상:
  - 정상 PDF 추출 (텍스트 레이어)
  - 빈 페이지 처리
  - 혼합 PDF (텍스트 + 빈 페이지)
  - 텍스트 레이어 없는 이미지 전용 페이지
  - 잘못된 경로 처리
  - 손상된 PDF 처리
  - sha256 불일치 처리 (ExtractionService)
  - min_chars 임계치 동작
  - PageResult 필드 정확성
  - 페이지 누락 없는 1:1 보존
  - 하위 호환 extract_pages() API
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.parsers.pdf_parser import (
    ExtractionMethod,
    ExtractionSummary,
    PageResult,
    PDFParser,
)

# ── 픽스처 경로 ─────────────────────────────────────────────────
FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "sample_pdfs"


@pytest.fixture(scope="module")
def parser() -> PDFParser:
    return PDFParser()


@pytest.fixture(scope="module")
def pdf_text_only() -> Path:
    p = FIXTURE_DIR / "sample_text_only.pdf"
    assert p.exists(), f"샘플 PDF 없음: {p} (generate_samples.py 실행 필요)"
    return p


@pytest.fixture(scope="module")
def pdf_mixed() -> Path:
    return FIXTURE_DIR / "sample_mixed.pdf"


@pytest.fixture(scope="module")
def pdf_image_only() -> Path:
    return FIXTURE_DIR / "sample_image_only.pdf"


@pytest.fixture(scope="module")
def pdf_single_page() -> Path:
    return FIXTURE_DIR / "sample_single_page.pdf"


@pytest.fixture(scope="module")
def pdf_corrupted() -> Path:
    return FIXTURE_DIR / "sample_corrupted.pdf"


# ════════════════════════════════════════════════════════════════
# 1. 기본 추출 — 텍스트 레이어 있는 PDF
# ════════════════════════════════════════════════════════════════

class TestExtractTextOnly:
    def test_returns_extraction_summary(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert isinstance(result, ExtractionSummary)

    def test_total_pages_is_five(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert result.total_pages == 5

    def test_all_pages_have_text_layer(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert result.success_pages == 5
        assert result.empty_pages == 0

    def test_pages_list_length_matches_total(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert len(result.pages) == result.total_pages

    def test_page_numbers_are_consecutive(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        page_numbers = [p.page_number for p in result.pages]
        assert page_numbers == list(range(1, result.total_pages + 1))

    def test_page_index_zero_based(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for i, page in enumerate(result.pages):
            assert page.page_index == i

    def test_text_not_empty_on_text_pages(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.text_length > 0

    def test_extraction_method_is_text_layer(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.extraction_method == "text_layer"

    def test_has_text_layer_true(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.has_text_layer is True

    def test_no_errors(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.error is None

    def test_block_count_positive(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.block_count > 0

    def test_char_count_equals_text_length(self, parser, pdf_text_only):
        """char_count와 text_length는 동일해야 한다."""
        result = parser.extract(pdf_text_only)
        for page in result.pages:
            assert page.char_count == page.text_length == len(page.text)

    def test_pymupdf_version_recorded(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert result.pymupdf_version
        assert "." in result.pymupdf_version

    def test_pdf_path_recorded(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        assert result.pdf_path == str(pdf_text_only)


# ════════════════════════════════════════════════════════════════
# 2. 빈 페이지 처리
# ════════════════════════════════════════════════════════════════

class TestMixedPages:
    """텍스트 페이지 + 빈 페이지 혼합 PDF."""

    def test_total_pages_is_five(self, parser, pdf_mixed):
        result = parser.extract(pdf_mixed)
        assert result.total_pages == 5

    def test_detects_empty_pages(self, parser, pdf_mixed):
        """홀수 페이지=텍스트, 짝수 페이지=빈 페이지."""
        result = parser.extract(pdf_mixed)
        assert result.empty_pages >= 1

    def test_no_page_skipped(self, parser, pdf_mixed):
        """페이지 누락 없이 모두 기록된다."""
        result = parser.extract(pdf_mixed)
        assert len(result.pages) == 5

    def test_empty_pages_have_no_text(self, parser, pdf_mixed):
        result = parser.extract(pdf_mixed)
        empty_pages = [p for p in result.pages if p.extraction_method == "empty"]
        for page in empty_pages:
            assert page.text_length == 0
            assert page.has_text_layer is False

    def test_empty_pages_have_empty_text(self, parser, pdf_mixed):
        result = parser.extract(pdf_mixed)
        empty_pages = [p for p in result.pages if p.extraction_method == "empty"]
        for page in empty_pages:
            assert page.text == "" or page.text.strip() == ""

    def test_text_pages_have_content(self, parser, pdf_mixed):
        result = parser.extract(pdf_mixed)
        text_pages = [p for p in result.pages if p.extraction_method == "text_layer"]
        for page in text_pages:
            assert page.text_length > 0

    def test_success_plus_empty_equals_total(self, parser, pdf_mixed):
        result = parser.extract(pdf_mixed)
        assert result.success_pages + result.empty_pages + result.error_pages == result.total_pages


# ════════════════════════════════════════════════════════════════
# 3. 이미지 전용 페이지 (텍스트 레이어 없음)
# ════════════════════════════════════════════════════════════════

class TestImageOnlyPages:
    def test_total_pages_is_two(self, parser, pdf_image_only):
        result = parser.extract(pdf_image_only)
        assert result.total_pages == 2

    def test_all_pages_are_empty(self, parser, pdf_image_only):
        """이미지만 있는 페이지는 텍스트 레이어 없음 → empty."""
        result = parser.extract(pdf_image_only)
        for page in result.pages:
            assert page.has_text_layer is False
            assert page.extraction_method in ("empty", "skipped")

    def test_all_pages_are_ocr_candidates(self, parser, pdf_image_only):
        """텍스트 0자 → min_chars=30 기준 모두 OCR 후보."""
        result = parser.extract(pdf_image_only, min_chars=30)
        assert len(result.ocr_candidates) == 2

    def test_no_page_missing(self, parser, pdf_image_only):
        result = parser.extract(pdf_image_only)
        assert len(result.pages) == result.total_pages


# ════════════════════════════════════════════════════════════════
# 4. 단일 페이지
# ════════════════════════════════════════════════════════════════

class TestSinglePage:
    def test_total_pages_is_one(self, parser, pdf_single_page):
        result = parser.extract(pdf_single_page)
        assert result.total_pages == 1

    def test_single_page_has_text(self, parser, pdf_single_page):
        result = parser.extract(pdf_single_page)
        assert result.pages[0].has_text_layer is True
        assert result.pages[0].text_length > 0

    def test_page_number_is_one(self, parser, pdf_single_page):
        result = parser.extract(pdf_single_page)
        assert result.pages[0].page_number == 1
        assert result.pages[0].page_index == 0


# ════════════════════════════════════════════════════════════════
# 5. 잘못된 경로 처리
# ════════════════════════════════════════════════════════════════

class TestInvalidPath:
    def test_nonexistent_file_raises_file_not_found(self, parser):
        with pytest.raises(FileNotFoundError, match="PDF 파일 없음"):
            parser.extract(Path("/nonexistent/path/file.pdf"))

    def test_get_page_count_nonexistent_raises(self, parser):
        with pytest.raises(FileNotFoundError):
            parser.get_page_count(Path("/nonexistent/file.pdf"))

    def test_directory_path_raises_file_not_found(self, parser, tmp_path):
        with pytest.raises(FileNotFoundError, match="경로가 파일이 아님"):
            parser.extract(tmp_path)


# ════════════════════════════════════════════════════════════════
# 6. 손상된 PDF 처리
# ════════════════════════════════════════════════════════════════

class TestCorruptedPDF:
    def test_corrupted_pdf_raises_runtime_error(self, parser, pdf_corrupted):
        """손상된 PDF는 RuntimeError를 발생시켜야 한다."""
        with pytest.raises(RuntimeError, match="PDF 열기 실패"):
            parser.extract(pdf_corrupted)


# ════════════════════════════════════════════════════════════════
# 7. min_chars 임계치 동작
# ════════════════════════════════════════════════════════════════

class TestMinCharsThreshold:
    def test_zero_min_chars_no_candidates(self, parser, pdf_text_only):
        """min_chars=0 이면 아무 페이지도 OCR 후보 아님."""
        result = parser.extract(pdf_text_only, min_chars=0)
        assert result.ocr_candidates == []

    def test_very_large_min_chars_all_candidates(self, parser, pdf_text_only):
        """min_chars=99999 이면 모든 페이지가 OCR 후보."""
        result = parser.extract(pdf_text_only, min_chars=99999)
        assert len(result.ocr_candidates) == result.total_pages

    def test_ocr_candidates_contain_page_numbers(self, parser, pdf_image_only):
        result = parser.extract(pdf_image_only, min_chars=10)
        for pn in result.ocr_candidates:
            assert isinstance(pn, int)
            assert 1 <= pn <= result.total_pages

    def test_ocr_candidates_match_text_length(self, parser, pdf_text_only):
        """ocr_candidates 에 속한 페이지는 실제로 text_length < min_chars 이어야 한다."""
        min_chars = 100
        result = parser.extract(pdf_text_only, min_chars=min_chars)
        for page in result.pages:
            if page.page_number in result.ocr_candidates:
                assert page.text_length < min_chars


# ════════════════════════════════════════════════════════════════
# 8. get_page_count
# ════════════════════════════════════════════════════════════════

class TestGetPageCount:
    def test_text_only_five_pages(self, parser, pdf_text_only):
        assert parser.get_page_count(pdf_text_only) == 5

    def test_single_page_one(self, parser, pdf_single_page):
        assert parser.get_page_count(pdf_single_page) == 1

    def test_image_only_two(self, parser, pdf_image_only):
        assert parser.get_page_count(pdf_image_only) == 2


# ════════════════════════════════════════════════════════════════
# 9. PageResult.to_dict() 직렬화
# ════════════════════════════════════════════════════════════════

class TestPageResultSerialization:
    def test_to_dict_contains_required_keys(self, parser, pdf_single_page):
        result = parser.extract(pdf_single_page)
        d = result.pages[0].to_dict()
        required_keys = {
            "page_index", "page_number", "text", "text_length", "char_count",
            "has_text_layer", "extraction_method", "block_count", "blocks", "error",
        }
        assert required_keys.issubset(d.keys())

    def test_to_dict_blocks_is_list(self, parser, pdf_single_page):
        result = parser.extract(pdf_single_page)
        d = result.pages[0].to_dict()
        assert isinstance(d["blocks"], list)

    def test_extraction_summary_to_dict(self, parser, pdf_text_only):
        result = parser.extract(pdf_text_only)
        d = result.to_dict()
        assert "total_pages" in d
        assert "success_pages" in d
        assert "empty_pages" in d
        assert "ocr_candidates" in d
        assert "pymupdf_version" in d


# ════════════════════════════════════════════════════════════════
# 10. 하위 호환 extract_pages() API
# ════════════════════════════════════════════════════════════════

class TestExtractPagesBackcompat:
    def test_extract_pages_returns_list_of_dicts(self, parser, pdf_text_only):
        pages = parser.extract_pages(pdf_text_only)
        assert isinstance(pages, list)
        assert all(isinstance(p, dict) for p in pages)

    def test_extract_pages_length(self, parser, pdf_text_only):
        pages = parser.extract_pages(pdf_text_only)
        assert len(pages) == 5

    def test_extract_pages_has_text_key(self, parser, pdf_text_only):
        pages = parser.extract_pages(pdf_text_only)
        for p in pages:
            assert "text" in p
            assert "page_number" in p
            assert "has_text_layer" in p


# ════════════════════════════════════════════════════════════════
# 11. 결정론적 추출 (동일 입력 → 동일 출력)
# ════════════════════════════════════════════════════════════════

class TestDeterminism:
    def test_same_result_on_repeated_calls(self, parser, pdf_text_only):
        result1 = parser.extract(pdf_text_only)
        result2 = parser.extract(pdf_text_only)
        for p1, p2 in zip(result1.pages, result2.pages):
            assert p1.text == p2.text
            assert p1.text_length == p2.text_length
            assert p1.extraction_method == p2.extraction_method
