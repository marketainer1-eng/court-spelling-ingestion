# app/repositories/ingest_job_repository.py
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rule import IngestJobStatusEnum, RuleIngestJob


class IngestJobRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, job_id: uuid.UUID) -> RuleIngestJob | None:
        stmt = select(RuleIngestJob).where(RuleIngestJob.id == job_id)
        return self._db.scalars(stmt).first()

    def get_by_sha256(self, sha256: str) -> RuleIngestJob | None:
        stmt = select(RuleIngestJob).where(RuleIngestJob.sha256 == sha256)
        return self._db.scalars(stmt).first()

    def create(self, job: RuleIngestJob) -> RuleIngestJob:
        self._db.add(job)
        self._db.flush()
        self._db.refresh(job)
        return job

    def update_status(
        self,
        job_id: uuid.UUID,
        status: IngestJobStatusEnum,
        error_message: str | None = None,
        processed_pages: int | None = None,
    ) -> RuleIngestJob | None:
        job = self.get_by_id(job_id)
        if job is None:
            return None
        job.status = status
        if error_message is not None:
            job.error_message = error_message
        if processed_pages is not None:
            job.processed_pages = processed_pages
        self._db.flush()
        return job

    def list(
        self,
        status: IngestJobStatusEnum | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[RuleIngestJob]:
        stmt = select(RuleIngestJob)
        if status is not None:
            stmt = stmt.where(RuleIngestJob.status == status)
        stmt = stmt.order_by(RuleIngestJob.created_at.desc()).offset(offset).limit(limit)
        return list(self._db.scalars(stmt).all())
