# app/services/structuring_service.py
"""
4부 구조 인식 및 섹션 분리 서비스.

처리 흐름:
  1. text/ 디렉터리에서 페이지 JSON 로드
  2. SectionParser로 4부 구조 인식
  3. structured/ 디렉터리에 섹션별 JSON 저장
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger
from app.parsers.section_parser import SectionParser

logger = get_logger(__name__)
settings = get_settings()


class StructuringService:
    def __init__(self) -> None:
        self._parser = SectionParser()

    def parse_structure(self, job_id: uuid.UUID) -> dict:
        """
        텍스트 추출 결과에서 4부 구조를 인식하고 섹션을 분리한다.

        Args:
            job_id: 대상 IngestJob UUID

        Returns:
            {"job_id": str, "parts": [...], "output_dir": str}

        Raises:
            FileNotFoundError: text/ 디렉터리가 없을 때
        """
        text_dir = settings.TEXT_DIR / str(job_id)
        if not text_dir.exists():
            raise FileNotFoundError(
                f"텍스트 추출 결과 없음: {text_dir}. "
                "먼저 'extract text' 명령을 실행하세요."
            )

        # 페이지 파일 로드 (정렬 필수 – deterministic)
        page_files = sorted(text_dir.glob("page_*.json"))
        if not page_files:
            raise FileNotFoundError(f"페이지 파일 없음: {text_dir}")

        pages = []
        for pf in page_files:
            pages.append(json.loads(pf.read_text(encoding="utf-8")))

        logger.info(
            "structuring.start",
            job_id=str(job_id),
            total_pages=len(pages),
        )

        structured = self._parser.parse(pages)

        # structured/ 디렉터리에 저장
        settings.ensure_dirs()
        out_dir = settings.STRUCTURED_DIR / str(job_id)
        out_dir.mkdir(parents=True, exist_ok=True)

        for part in structured["parts"]:
            part_file = out_dir / f"part_{part['part_number']:02d}.json"
            part_file.write_text(
                json.dumps(part, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        summary = {
            "job_id": str(job_id),
            "total_parts": len(structured["parts"]),
            "output_dir": str(out_dir),
            "parts": [
                {
                    "part_number": p["part_number"],
                    "title": p["title"],
                    "category": p["category"],
                    "section_count": len(p.get("sections", [])),
                    "page_range": p.get("page_range"),
                }
                for p in structured["parts"]
            ],
        }

        summary_file = out_dir / "_summary.json"
        summary_file.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        logger.info(
            "structuring.completed",
            job_id=str(job_id),
            parts=summary["total_parts"],
        )
        return summary
