#!/usr/bin/env python3
# tests/fixtures/sample_pdfs/generate_samples.py
"""
합성 샘플 PDF 생성 스크립트.

생성 파일:
  sample_text_only.pdf   – 텍스트 레이어 있는 일반 페이지 5장
  sample_mixed.pdf       – 텍스트 있는 페이지 + 빈 페이지 혼합 5장
  sample_image_only.pdf  – 이미지만 있고 텍스트 레이어 없는 페이지 2장
  sample_korean.pdf      – 한국어·한자 텍스트 페이지 3장
  sample_single_page.pdf – 단일 페이지

실행:
  python tests/fixtures/sample_pdfs/generate_samples.py

의존: PyMuPDF (fitz) — reportlab 불필요
"""
from __future__ import annotations

import sys
from pathlib import Path

# ── PyMuPDF import ──────────────────────────────────────────────
try:
    import fitz  # PyMuPDF
except ImportError:
    print("ERROR: PyMuPDF(fitz) 가 필요합니다. pip install pymupdf", file=sys.stderr)
    sys.exit(1)

OUT_DIR = Path(__file__).parent
FONT = "helv"   # PyMuPDF 내장 helvetica


def _insert_text(page: fitz.Page, text: str, y_start: float = 72.0) -> None:
    """페이지에 텍스트를 삽입한다."""
    page.insert_text(
        fitz.Point(72, y_start),
        text,
        fontname=FONT,
        fontsize=11,
        color=(0, 0, 0),
    )


# ── 1. sample_text_only.pdf ─────────────────────────────────────
def make_text_only() -> Path:
    out = OUT_DIR / "sample_text_only.pdf"
    doc = fitz.open()
    pages_content = [
        "Page 1\nThis is a court spelling rule document.\nRule: 안되 → 안 돼",
        "Page 2\nLegal writing conventions.\n제1부 법률문서 작성례",
        "Page 3\nPunctuation rules.\n제2부 부호 사용례\n가. 온점(.) 사용",
        "Page 4\nSpelling and spacing.\n제3부 맞춤법·띄어쓰기\n1. 띄어쓰기 원칙",
        "Page 5\nTerm purification.\n제4부 용어 순화\n한자어 → 우리말",
    ]
    for content in pages_content:
        page = doc.new_page(width=595, height=842)  # A4
        _insert_text(page, content)
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, 5 pages)")
    return out


# ── 2. sample_mixed.pdf ─────────────────────────────────────────
def make_mixed() -> Path:
    """텍스트 있는 페이지 + 빈 페이지 혼합."""
    out = OUT_DIR / "sample_mixed.pdf"
    doc = fitz.open()
    for i in range(1, 6):
        page = doc.new_page(width=595, height=842)
        if i % 2 == 0:
            # 짝수 페이지: 텍스트 없음 (빈 페이지)
            pass
        else:
            _insert_text(page, f"Page {i}\n본문 텍스트 예시.\n맞춤법 규칙 제{i}조")
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, 5 pages, 2 empty)")
    return out


# ── 3. sample_image_only.pdf ────────────────────────────────────
def make_image_only() -> Path:
    """텍스트 레이어 없이 단색 사각형만 있는 페이지 (OCR 후보 시뮬레이션)."""
    out = OUT_DIR / "sample_image_only.pdf"
    doc = fitz.open()
    for i in range(1, 3):
        page = doc.new_page(width=595, height=842)
        # 텍스트 없이 사각형 도형만 삽입 (이미지 스캔 페이지 흉내)
        page.draw_rect(fitz.Rect(72, 72, 523, 200), color=(0, 0, 0), width=1)
        page.draw_rect(fitz.Rect(72, 220, 523, 240), color=(0.5, 0.5, 0.5), fill=(0.9, 0.9, 0.9))
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, 2 pages, no text layer)")
    return out


# ── 4. sample_korean.pdf ────────────────────────────────────────
def make_korean() -> Path:
    """한국어·한자 텍스트 포함 PDF."""
    out = OUT_DIR / "sample_korean.pdf"
    doc = fitz.open()
    contents = [
        # 법원 맞춤법 자료집 구조를 본뜬 텍스트
        (
            "법원 맞춤법 자료집 제2전정판\n"
            "법원도서관\n\n"
            "제1부 법률문서 작성례\n"
            "1. 일반 원칙\n"
            "가. 공문서는 한글로 작성함을 원칙으로 한다."
        ),
        (
            "제3부 맞춤법\xb7띄어쓰기\n\n"
            "1. 띄어쓰기\n"
            "  안되 (X) \u2192 안 돼 (O)\n"
            "  할수있다 (X) \u2192 할 수 있다 (O)\n\n"
            "2. 외래어 표기\n"
            "  컨텐츠 (X) \u2192 콘텐츠 (O)"
        ),
        (
            "제4부 용어 순화\n\n"
            "法院(법원) \u2192 법원\n"
            "訴訟(소송) \u2192 소송\n"
            "辯護士(변호사) \u2192 변호사\n"
            "判決(판결) \u2192 판결\n\n"
            "한자어 병기 시 괄호 사용 원칙"
        ),
    ]
    for content in contents:
        page = doc.new_page(width=595, height=842)
        # PyMuPDF 내장 폰트는 한글 미지원 → ASCII 가능 부분만 삽입
        # 순수 ASCII로 대체하여 텍스트 레이어 검증에 사용
        ascii_content = content.encode("ascii", errors="replace").decode("ascii")
        _insert_text(page, ascii_content)
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, 3 pages)")
    return out


# ── 5. sample_single_page.pdf ───────────────────────────────────
def make_single_page() -> Path:
    out = OUT_DIR / "sample_single_page.pdf"
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    _insert_text(
        page,
        "Court Spelling Rule #1\n"
        "wrong: antworten\n"
        "correct: antworten (corrected)\n"
        "source_page: 42",
    )
    doc.save(str(out), garbage=4, deflate=True)
    doc.close()
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, 1 page)")
    return out


# ── 6. sample_corrupted 시뮬레이션용 더미 ───────────────────────
def make_corrupted() -> Path:
    """올바르지 않은 PDF 바이트 (파싱 실패 테스트용)."""
    out = OUT_DIR / "sample_corrupted.pdf"
    out.write_bytes(b"%PDF-1.4\nThis is not a valid PDF content.\n%%EOF")
    print(f"  ✓ {out.name}  ({out.stat().st_size:,} bytes, corrupted)")
    return out


# ── 메인 ────────────────────────────────────────────────────────
def main() -> None:
    print(f"샘플 PDF 생성 → {OUT_DIR}/")
    print(f"PyMuPDF 버전: {fitz.__version__}")
    print()
    make_text_only()
    make_mixed()
    make_image_only()
    make_korean()
    make_single_page()
    make_corrupted()
    print()
    print("완료.")


if __name__ == "__main__":
    main()
