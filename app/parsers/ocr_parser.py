# app/parsers/ocr_parser.py
"""
Tesseract OCR 보강 파서.

텍스트 추출 결과에서 char_count가 min_text_len 미만인 페이지에 대해서만
OCR을 실행하여 텍스트를 보강한다.
OCR은 PDF 파서 결과를 완전히 대체하지 않고, 텍스트가 부족한 페이지에만 보강한다.
"""
from __future__ import annotations

import io
from pathlib import Path

import fitz  # PyMuPDF


class OCRParser:
    """Tesseract OCR 보강 파서."""

    def __init__(self) -> None:
        self._tesseract_available: bool | None = None

    def _check_tesseract(self) -> bool:
        if self._tesseract_available is None:
            try:
                import pytesseract
                pytesseract.get_tesseract_version()
                self._tesseract_available = True
            except Exception:
                self._tesseract_available = False
        return self._tesseract_available

    def augment_pages(
        self,
        pages: list[dict],
        pdf_path: Path,
        min_text_len: int = 50,
        lang: str = "kor+eng",
        dpi: int = 300,
    ) -> list[dict]:
        """
        텍스트가 부족한 페이지에 OCR 보강 적용.

        Args:
            pages: PDFParser.extract_pages() 결과
            pdf_path: 원본 PDF 경로 (OCR용 이미지 렌더링)
            min_text_len: 이 길이 미만이면 OCR 보강 대상
            lang: Tesseract 언어 코드
            dpi: 렌더링 DPI (300 권장)

        Returns:
            보강된 pages 리스트 (원본 페이지는 수정하지 않고 새 dict 반환)
        """
        if not self._check_tesseract():
            import warnings
            warnings.warn(
                "Tesseract를 찾을 수 없습니다. OCR 보강을 건너뜁니다. "
                "설치: sudo apt-get install tesseract-ocr tesseract-ocr-kor",
                RuntimeWarning,
                stacklevel=2,
            )
            return pages

        try:
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            raise ImportError(
                "pytesseract 또는 Pillow가 설치되지 않았습니다: pip install pytesseract Pillow"
            ) from exc

        doc = fitz.open(str(pdf_path))
        augmented: list[dict] = []

        with doc:
            for page_data in pages:
                page_number = page_data["page_number"]
                original_text = page_data["text"]

                if len(original_text.strip()) >= min_text_len:
                    # 텍스트 충분 → OCR 불필요
                    augmented.append({**page_data, "ocr_applied": False})
                    continue

                # OCR 적용
                page_idx = page_number - 1
                if page_idx >= len(doc):
                    augmented.append({**page_data, "ocr_applied": False})
                    continue

                page = doc[page_idx]
                mat = fitz.Matrix(dpi / 72, dpi / 72)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img_data = pix.tobytes("png")
                img = Image.open(io.BytesIO(img_data))

                try:
                    ocr_text = pytesseract.image_to_string(img, lang=lang)
                except Exception as exc:
                    # OCR 실패 시 원문 유지 (조용히 넘기지 않고 메타에 기록)
                    augmented.append({
                        **page_data,
                        "ocr_applied": False,
                        "ocr_error": str(exc),
                    })
                    continue

                # OCR 텍스트로 보강 (원문 보존 + OCR 추가)
                merged_text = original_text + "\n[OCR]\n" + ocr_text if original_text.strip() else ocr_text
                augmented.append({
                    **page_data,
                    "text": merged_text,
                    "char_count": len(merged_text),
                    "ocr_applied": True,
                    "ocr_text": ocr_text,
                })

        return augmented
