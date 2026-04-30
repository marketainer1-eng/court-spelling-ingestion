# app/parsers/pdf_parser.py
"""
PyMuPDF 기반 PDF 텍스트 추출기.

설계 원칙:
  1. deterministic 추출 — LLM/추정 금지. 텍스트 레이어 직독.
  2. 페이지 누락 없이 1:1 보존 — 빈 페이지도 기록.
  3. 원문 충실도 우선 — 임의 전처리(공백 정규화 등) 금지.
  4. 실패는 명시적으로 기록 — 예외가 아닌 메타데이터로.
  5. 한자 포함 텍스트 원문 보존.

출력 스키마 (PageResult):
  page_index        int   0-based 물리 페이지 인덱스
  page_number       int   1-based (page_index + 1)
  text              str   원문 텍스트 (전처리 없음)
  text_length       int   len(text)
  char_count        int   공백·줄바꿈 포함 문자 수 (== text_length)
  has_text_layer    bool  텍스트 블록이 1개 이상 존재
  extraction_method str   "text_layer" | "empty" | "skipped"
  block_count       int   텍스트 블록 수
  blocks            list  PyMuPDF block 상세 (좌표·내용)
  error             str|None  페이지 추출 중 발생한 오류 메시지
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import fitz  # PyMuPDF


# ── 타입 ────────────────────────────────────────────────────────

ExtractionMethod = Literal["text_layer", "empty", "skipped"]


@dataclass
class BlockInfo:
    """PyMuPDF 텍스트 블록 하나."""
    x0: float
    y0: float
    x1: float
    y1: float
    text: str
    block_no: int
    block_type: int  # 0=text, 1=image


@dataclass
class PageResult:
    """단일 페이지 추출 결과."""
    page_index: int                           # 0-based 물리 인덱스
    page_number: int                          # 1-based
    text: str                                 # 원문 전체 텍스트
    text_length: int                          # len(text)
    char_count: int                           # == text_length (별도 집계용)
    has_text_layer: bool                      # 텍스트 블록 ≥ 1
    extraction_method: ExtractionMethod
    block_count: int
    blocks: list[BlockInfo] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "page_index": self.page_index,
            "page_number": self.page_number,
            "text": self.text,
            "text_length": self.text_length,
            "char_count": self.char_count,
            "has_text_layer": self.has_text_layer,
            "extraction_method": self.extraction_method,
            "block_count": self.block_count,
            "blocks": [
                {
                    "x0": b.x0, "y0": b.y0, "x1": b.x1, "y1": b.y1,
                    "text": b.text, "block_no": b.block_no, "block_type": b.block_type,
                }
                for b in self.blocks
            ],
            "error": self.error,
        }


@dataclass
class ExtractionSummary:
    """PDF 전체 추출 요약."""
    pdf_path: str
    total_pages: int
    success_pages: int       # text_layer
    empty_pages: int         # empty (텍스트 없음)
    error_pages: int         # 추출 중 오류 발생
    skipped_pages: int       # skipped (현재 미사용, 확장용)
    ocr_candidates: list[int]  # page_number 목록 (min_chars 미만)
    pymupdf_version: str
    pages: list[PageResult] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "pdf_path": self.pdf_path,
            "total_pages": self.total_pages,
            "success_pages": self.success_pages,
            "empty_pages": self.empty_pages,
            "error_pages": self.error_pages,
            "skipped_pages": self.skipped_pages,
            "ocr_candidates": self.ocr_candidates,
            "pymupdf_version": self.pymupdf_version,
        }


# ── 파서 ────────────────────────────────────────────────────────

class PDFParser:
    """
    PyMuPDF 기반 페이지 단위 텍스트 추출기.

    사용 예:
        parser = PDFParser()
        summary = parser.extract(Path("sample.pdf"), min_chars=30)
        for page in summary.pages:
            print(page.page_number, page.text_length, page.extraction_method)
    """

    # PyMuPDF get_text 플래그: 원문 보존 (좌-우-위-아래 읽기 순서)
    _TEXT_FLAGS: int = (
        fitz.TEXT_PRESERVE_WHITESPACE
        | fitz.TEXT_PRESERVE_LIGATURES
        | fitz.TEXT_MEDIABOX_CLIP
    )

    def __init__(self) -> None:
        self._version = fitz.__version__

    # ── 공개 API ────────────────────────────────────────────────

    def extract(
        self,
        pdf_path: Path,
        min_chars: int = 30,
    ) -> ExtractionSummary:
        """
        PDF 전체 페이지를 추출하여 ExtractionSummary를 반환한다.

        Args:
            pdf_path:   추출 대상 PDF 파일 경로
            min_chars:  OCR 보강 후보 판정 임계치 (text_length < min_chars)

        Returns:
            ExtractionSummary (pages 리스트 포함)

        Raises:
            FileNotFoundError: 파일 없음
            RuntimeError:      PDF 열기 실패 (암호화·손상 등)
        """
        self._validate_path(pdf_path)
        doc = self._open_doc(pdf_path)

        pages: list[PageResult] = []
        with doc:
            total = len(doc)
            for page_idx in range(total):
                result = self._extract_page(doc, page_idx)
                pages.append(result)

        ocr_candidates = [
            p.page_number
            for p in pages
            if p.text_length < min_chars and p.extraction_method != "skipped"
        ]

        return ExtractionSummary(
            pdf_path=str(pdf_path),
            total_pages=len(pages),
            success_pages=sum(1 for p in pages if p.extraction_method == "text_layer"),
            empty_pages=sum(1 for p in pages if p.extraction_method == "empty"),
            error_pages=sum(1 for p in pages if p.error is not None),
            skipped_pages=sum(1 for p in pages if p.extraction_method == "skipped"),
            ocr_candidates=ocr_candidates,
            pymupdf_version=self._version,
            pages=pages,
        )

    def get_page_count(self, pdf_path: Path) -> int:
        """PDF 총 페이지 수만 빠르게 반환한다."""
        self._validate_path(pdf_path)
        with self._open_doc(pdf_path) as doc:
            return len(doc)

    # ── 내부 메서드 ─────────────────────────────────────────────

    def _validate_path(self, pdf_path: Path) -> None:
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF 파일 없음: {pdf_path}")
        if not pdf_path.is_file():
            raise FileNotFoundError(f"경로가 파일이 아님: {pdf_path}")

    def _open_doc(self, pdf_path: Path) -> fitz.Document:
        try:
            doc = fitz.open(str(pdf_path))
        except Exception as exc:
            raise RuntimeError(f"PDF 열기 실패: {pdf_path} — {exc}") from exc
        if doc.is_encrypted:
            doc.close()
            raise RuntimeError(f"암호화된 PDF: {pdf_path}")
        return doc

    def _extract_page(self, doc: fitz.Document, page_idx: int) -> PageResult:
        """
        단일 페이지 추출. 오류 발생 시 error 필드에 기록하고 계속 진행.
        """
        page_number = page_idx + 1
        base = dict(
            page_index=page_idx,
            page_number=page_number,
            text="",
            text_length=0,
            char_count=0,
            has_text_layer=False,
            extraction_method="empty",
            block_count=0,
        )

        try:
            page: fitz.Page = doc[page_idx]

            # 텍스트 블록 추출 (sort=True: 읽기 순서 정렬)
            raw_blocks = page.get_text("blocks", sort=True, flags=self._TEXT_FLAGS)
            text_blocks: list[BlockInfo] = []
            for b in raw_blocks:
                # b = (x0, y0, x1, y1, text, block_no, block_type)
                if b[6] == 0:  # 텍스트 블록만
                    text_blocks.append(
                        BlockInfo(
                            x0=round(b[0], 2),
                            y0=round(b[1], 2),
                            x1=round(b[2], 2),
                            y1=round(b[3], 2),
                            text=b[4],
                            block_no=b[5],
                            block_type=b[6],
                        )
                    )

            # 전체 텍스트 (원문 그대로, 전처리 없음)
            full_text: str = page.get_text("text", sort=True, flags=self._TEXT_FLAGS)

            has_text = len(text_blocks) > 0
            method: ExtractionMethod = "text_layer" if has_text else "empty"

            return PageResult(
                page_index=page_idx,
                page_number=page_number,
                text=full_text,
                text_length=len(full_text),
                char_count=len(full_text),
                has_text_layer=has_text,
                extraction_method=method,
                block_count=len(text_blocks),
                blocks=text_blocks,
                error=None,
            )

        except Exception as exc:
            # 오류가 발생해도 다른 페이지는 계속 진행 (원칙 6)
            return PageResult(
                page_index=page_idx,
                page_number=page_number,
                text="",
                text_length=0,
                char_count=0,
                has_text_layer=False,
                extraction_method="skipped",
                block_count=0,
                blocks=[],
                error=str(exc),
            )

    # ── 하위 호환 API (기존 extraction_service 연동) ─────────────

    def extract_pages(self, pdf_path: Path) -> list[dict]:
        """
        기존 ExtractionService 호환 메서드.
        내부적으로 extract()를 호출하고 dict 목록으로 반환한다.
        """
        summary = self.extract(pdf_path)
        return [p.to_dict() for p in summary.pages]
