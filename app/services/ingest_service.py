# app/services/ingest_service.py
"""
PDF 원본 보존 및 메타데이터 등록 서비스.

처리 흐름:
  1. PDF 파일 존재 확인
  2. SHA-256 해시 계산
  3. 중복 등록 확인 (idempotent: 동일 sha256이면 기존 job 반환)
  4. raw/ 디렉터리로 파일 복사 (원본 보존)
  5. metadata.json 생성
  6. DB에 RuleIngestJob 등록
"""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.rule import IngestJobStatusEnum, RuleIngestJob
from app.repositories.ingest_job_repository import IngestJobRepository

logger = get_logger(__name__)
settings = get_settings()

# 자료집 고정 메타데이터
COURT_SPELLING_META = {
    "title": "법원 맞춤법 자료집",
    "edition": "제2전정판",
    "publisher": "법원도서관",
    "registration_number": "32-9740124-001647-01",
    "license_review_required": True,
}


def compute_sha256(path: Path) -> str:
    """파일 SHA-256 해시 계산."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class IngestService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._repo = IngestJobRepository(db)

    def add(self, source_path: Path) -> RuleIngestJob:
        """
        PDF 원본을 등록한다.

        Args:
            source_path: 등록할 PDF 파일 경로

        Returns:
            생성되거나 기존에 존재하는 RuleIngestJob

        Raises:
            FileNotFoundError: source_path 파일이 없을 때
            ValueError: PDF 파일이 아닐 때
        """
        if not source_path.exists():
            raise FileNotFoundError(f"PDF 파일을 찾을 수 없습니다: {source_path}")
        if source_path.suffix.lower() != ".pdf":
            raise ValueError(f"PDF 파일만 등록 가능합니다: {source_path}")

        logger.info("ingest.computing_hash", source=str(source_path))
        sha256 = compute_sha256(source_path)

        # idempotent: 동일 sha256이면 기존 job 반환
        existing = self._repo.get_by_sha256(sha256)
        if existing is not None:
            logger.info(
                "ingest.duplicate_skipped",
                sha256=sha256,
                job_id=str(existing.id),
            )
            return existing

        # raw/ 디렉터리로 복사 (원본 파일명 보존)
        settings.ensure_dirs()
        dest_path = settings.RAW_DIR / source_path.name
        if not dest_path.exists():
            shutil.copy2(source_path, dest_path)
            logger.info("ingest.file_copied", dest=str(dest_path))
        else:
            logger.info("ingest.file_already_in_raw", dest=str(dest_path))

        ingested_at = datetime.now(timezone.utc)

        # metadata.json 생성
        metadata = {
            **COURT_SPELLING_META,
            "source_path": str(dest_path),
            "sha256": sha256,
            "ingested_at": ingested_at.isoformat(),
            "license_review_required": True,
        }
        meta_path = settings.RAW_DIR / f"{source_path.stem}_metadata.json"
        meta_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("ingest.metadata_written", path=str(meta_path))

        # DB 등록
        job = RuleIngestJob(
            id=uuid.uuid4(),
            source_path=str(dest_path),
            sha256=sha256,
            title=COURT_SPELLING_META["title"],
            edition=COURT_SPELLING_META["edition"],
            publisher=COURT_SPELLING_META["publisher"],
            registration_number=COURT_SPELLING_META["registration_number"],
            license_review_required=True,
            status=IngestJobStatusEnum.pending,
            metadata_json=metadata,
            ingested_at=ingested_at,
        )
        job = self._repo.create(job)
        self._db.commit()

        logger.info(
            "ingest.job_created",
            job_id=str(job.id),
            sha256=sha256,
            source=str(dest_path),
        )
        return job
