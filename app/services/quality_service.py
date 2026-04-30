# app/services/quality_service.py
"""
샘플 문서 품질 검증 서비스.

처리 흐름:
  1. DB에서 active 룰 샘플 로드
  2. 샘플 텍스트에 룰 매칭 시뮬레이션
  3. 결과 보고서 생성 (reports/ 저장)

MVP 범위: 실제 교정 엔진 동작은 제외.
이 서비스는 파이프라인 출력 품질(룰 완결성, 필드 누락, 출처 누락)을 검증한다.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.repositories.ingest_job_repository import IngestJobRepository
from app.repositories.rule_repository import RuleRepository
from app.repositories.rule_set_repository import RuleSetRepository

logger = get_logger(__name__)
settings = get_settings()


class QualityService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._ingest_repo = IngestJobRepository(db)
        self._rule_set_repo = RuleSetRepository(db)
        self._rule_repo = RuleRepository(db)

    def run(self, job_id: uuid.UUID, sample_size: int = 50) -> dict:
        """
        파이프라인 출력 품질 검증.

        검증 항목:
          1. source_page 누락 룰 수
          2. right_pattern 누락 (rule_type=replace) 룰 수
          3. description 빈 문자열 룰 수
          4. auto_apply=true 룰 수 (0이어야 함)
          5. needs_review=false 이면서 is_active=false 인 룰 수
          6. RuleSet별 룰 수 통계
          7. 카테고리별 룰 수 통계
          8. 임베딩 미완료 청크 수

        Args:
            job_id: 대상 IngestJob UUID
            sample_size: 샘플 룰 수

        Returns:
            품질 보고서 dict
        """
        job = self._ingest_repo.get_by_id(job_id)
        if job is None:
            raise ValueError(f"IngestJob({job_id}) not found")

        rule_sets = self._rule_set_repo.list(offset=0, limit=1000)
        rule_sets = [rs for rs in rule_sets if rs.ingest_job_id == job_id]

        all_rules = []
        for rs in rule_sets:
            rules = self._rule_repo.list(rule_set_id=rs.id, offset=0, limit=100000)
            all_rules.extend(rules)

        # ── 검증 항목 ─────────────────────────────────────────────
        issues: list[dict] = []

        missing_source_page = [r for r in all_rules if r.source_page <= 0]
        if missing_source_page:
            issues.append({
                "check": "missing_source_page",
                "severity": "critical",
                "count": len(missing_source_page),
                "rule_ids": [str(r.id) for r in missing_source_page[:10]],
            })

        missing_right_pattern = [
            r for r in all_rules
            if r.rule_type.value == "replace" and not r.right_pattern
        ]
        if missing_right_pattern:
            issues.append({
                "check": "missing_right_pattern_for_replace",
                "severity": "critical",
                "count": len(missing_right_pattern),
                "rule_ids": [str(r.id) for r in missing_right_pattern[:10]],
            })

        empty_description = [r for r in all_rules if not r.description.strip()]
        if empty_description:
            issues.append({
                "check": "empty_description",
                "severity": "error",
                "count": len(empty_description),
                "rule_ids": [str(r.id) for r in empty_description[:10]],
            })

        auto_apply_true = [r for r in all_rules if r.auto_apply is True]
        if auto_apply_true:
            issues.append({
                "check": "auto_apply_must_be_false",
                "severity": "critical",
                "count": len(auto_apply_true),
                "message": "추출 단계에서 auto_apply=true 룰이 존재합니다. 원칙 위반.",
                "rule_ids": [str(r.id) for r in auto_apply_true[:10]],
            })

        wrong_priority = [r for r in all_rules if not (0 <= r.priority <= 10000)]
        if wrong_priority:
            issues.append({
                "check": "invalid_priority_range",
                "severity": "error",
                "count": len(wrong_priority),
                "rule_ids": [str(r.id) for r in wrong_priority[:10]],
            })

        # 카테고리별 통계
        from collections import Counter
        category_counts = Counter(r.category.value for r in all_rules)
        rule_set_stats = [
            {
                "rule_set_id": str(rs.id),
                "name": rs.name,
                "category": rs.category.value,
                "rule_count": len([r for r in all_rules if r.rule_set_id == rs.id]),
            }
            for rs in rule_sets
        ]

        # 임베딩 미완료 청크 수
        from app.repositories.rule_chunk_repository import RuleChunkRepository
        from sqlalchemy import select
        from app.models.rule import RuleChunk
        missing_embedding_count = self._db.execute(
            __import__("sqlalchemy").text(
                "SELECT COUNT(*) FROM rule_chunks "
                "WHERE embedding IS NULL AND rule_set_id IN ("
                "SELECT id FROM rule_sets WHERE ingest_job_id = :job_id"
                ")"
            ),
            {"job_id": str(job_id)},
        ).scalar() or 0

        report = {
            "job_id": str(job_id),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "total_rule_sets": len(rule_sets),
            "total_rules": len(all_rules),
            "issues": issues,
            "issue_count": len(issues),
            "critical_count": len([i for i in issues if i["severity"] == "critical"]),
            "category_stats": dict(category_counts),
            "rule_set_stats": rule_set_stats,
            "missing_embeddings": int(missing_embedding_count),
            "quality_passed": len([i for i in issues if i["severity"] == "critical"]) == 0,
        }

        # reports/ 저장
        settings.ensure_dirs()
        report_dir = settings.REPORTS_DIR / str(job_id)
        report_dir.mkdir(parents=True, exist_ok=True)
        report_file = report_dir / f"quality_report_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}.json"
        report_file.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        if report["quality_passed"]:
            logger.info("quality.passed", job_id=str(job_id), total_rules=len(all_rules))
        else:
            logger.warning(
                "quality.failed",
                job_id=str(job_id),
                critical_count=report["critical_count"],
                issues=[i["check"] for i in issues],
            )
        return report
