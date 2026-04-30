# app/parsers/pdf_parser.py
"""
PyMuPDF 기반 PDF 텍스트 추출기.

원칙:
  - 페이지 단위 추출 (page_number는 1-based)
  - 텍스트 원문 충실도 우선 (임의 전처리 금지)
  - 한자 포함 텍스트 원문 그대로 보존
  - 빈 페이지도 기록 (skip 금지)
"""
from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF


class PDFParser:
    """PyMuPDF를 사용한 페이지 단위 텍스트 추출."""

    def extract_pages(self, pdf_path: Path) -> list[dict]:
        """
        PDF에서 페이지별 텍스트를 추출한다.

        Args:
            pdf_path: PDF 파일 경로

        Returns:
            list of {
                "page_number": int,       # 1-based
                "text": str,              # 원문 텍스트 (trim 없음)
                "char_count": int,
                "block_count": int,
                "blocks": list[dict],     # PyMuPDF block 정보
            }

        Raises:
            FileNotFoundError: pdf_path 없을 때
            RuntimeError: PDF 열기 실패 시
        """
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF 파일 없음: {pdf_path}")

        try:
            doc = fitz.open(str(pdf_path))
        except Exception as exc:
            raise RuntimeError(f"PDF 열기 실패: {pdf_path} – {exc}") from exc

        pages: list[dict] = []

        with doc:
            for page_idx in range(len(doc)):
                page = doc[page_idx]
                page_number = page_idx + 1  # 1-based

                # 텍스트 블록 단위 추출 (원문 순서 유지)
                blocks_raw = page.get_text("blocks", sort=True)
                blocks = [
                    {
                        "x0": b[0], "y0": b[1], "x1": b[2], "y1": b[3],
                        "text": b[4],
                        "block_no": b[5],
                        "block_type": b[6],  # 0=text, 1=image
                    }
                    for b in blocks_raw
                    if b[6] == 0  # 텍스트 블록만
                ]

                full_text = page.get_text("text")

                pages.append({
                    "page_number": page_number,
                    "text": full_text,          # 원문 그대로
                    "char_count": len(full_text),
                    "block_count": len(blocks),
                    "blocks": blocks,
                })

        return pages

    def get_page_count(self, pdf_path: Path) -> int:
        """PDF 총 페이지 수 반환."""
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF 파일 없음: {pdf_path}")
        with fitz.open(str(pdf_path)) as doc:
            return len(doc)
