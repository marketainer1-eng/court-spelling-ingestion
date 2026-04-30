# app/services/extraction_service.py
"""
텍스트 추출 서비스.

처리 흐름:
  1. raw/ 에서 PDF 경로 확인
  2. PDFParser로 페이지 단위 텍스트 추출
  3. OCR 옵션이 활성화된 경우 OCRParser로 보강
  4. text/ 디렉터리에 페이지별 JSON 저장
  5. 전체 추출 결과 반환
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.rule import IngestJobStatusEnum
from app.parsers.ocr_parser import OCRParser
from app.parsers.pdf_parser import PDFParser
from app.repositories.ingest_job_repository import IngestJobRepository

logger = get_logger(__name__)
settings = get_settings()


class ExtractionService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._repo = IngestJobRepository(db)
        self._pdf_parser = PDFParser()
        self._ocr_parser = OCRParser()

    def extract_text(
        self,
        job_id: uuid.UUID,
        use_ocr: bool = False,
        ocr_min_text_len: int = 50,
    ) -> dict:
        """
        페이지 단위 텍스트 추출.

        Args:
            job_id: 대상 IngestJob UUID
            use_ocr: OCR 보강 여부 (텍스트 길이 부족 페이지에만 적용)
            ocr_min_text_len: OCR 보강 기준 텍스트 최소 길이

        Returns:
            {"job_id": str, "total_pages": int, "output_dir": str, "pages": [...]}

        Raises:
            ValueError: job_id 가 존재하지 않을 때
            FileNotFoundError: PDF 파일이 없을 때
        """
        job = self._repo.get_by_id(job_id)
        if job is None:
            raise ValueError(f"IngestJob({job_id}) not found")

        pdf_path = Path(job.source_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF 파일 없음: {pdf_path}")

        self._repo.update_status(job_id, IngestJobStatusEnum.running)
        self._db.commit()

        logger.info("extraction.start", job_id=str(job_id), pdf=str(pdf_path))

        try:
            pages = self._pdf_parser.extract_pages(pdf_path)
            logger.info("extraction.pdf_done", job_id=str(job_id), pages=len(pages))

            if use_ocr:
                pages = self._ocr_parser.augment_pages(
                    pages=pages,
                    pdf_path=pdf_path,
                    min_text_len=ocr_min_text_len,
                )
                logger.info("extraction.ocr_done", job_id=str(job_id))

            # text/ 디렉터리에 저장
            settings.ensure_dirs()
            out_dir = settings.TEXT_DIR / str(job_id)
            out_dir.mkdir(parents=True, exist_ok=True)

            for page in pages:
                page_file = out_dir / f"page_{page['page_number']:04d}.json"
                page_file.write_text(
                    json.dumps(page, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )

            # 전체 결과 저장
            summary = {
                "job_id": str(job_id),
                "total_pages": len(pages),
                "output_dir": str(out_dir),
                "use_ocr": use_ocr,
                "pages": pages,
            }
            summary_file = out_dir / "_summary.json"
            summary_file.write_text(
                json.dumps(
                    {k: v for k, v in summary.items() if k != "pages"},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            self._repo.update_status(
                job_id,
                IngestJobStatusEnum.completed,
                processed_pages=len(pages),
            )
            self._db.commit()

            logger.info(
                "extraction.completed",
                job_id=str(job_id),
                total_pages=len(pages),
                out_dir=str(out_dir),
            )
            return summary

        except Exception as exc:
            self._repo.update_status(
                job_id,
                IngestJobStatusEnum.failed,
                error_message=str(exc),
            )
            self._db.commit()
            logger.error("extraction.failed", job_id=str(job_id), error=str(exc))
            raise
