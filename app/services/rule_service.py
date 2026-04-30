# app/services/rule_service.py
"""
룰 후보 추출 및 Pydantic 검증 서비스.

처리 흐름:
  1. structured/ 에서 섹션 JSON 로드
  2. RuleExtractor로 룰 후보 추출 (deterministic)
  3. Pydantic RuleCreate 검증
  4. rules_candidate/ 에 저장
  5. (load 단계) DB에 idempotent 적재

원칙:
  - auto_apply=false, needs_review=true 강제
  - priority 기본값 100 (추출 단계에서 변경 금지)
  - 출처 페이지 없는 룰 생성 금지
  - 단일 항목에서 여러 룰 추출 시 분리 (합치기 금지)
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.schemas.rule import RuleCreate, RuleSetCreate
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.rule import (
    Rule,
    RuleAuditChangeKindEnum,
    RuleAuditLog,
    RuleExample,
    RuleException,
    RuleSet,
    RuleSynonym,
)
from app.parsers.rule_extractor import RuleExtractor
from app.repositories.ingest_job_repository import IngestJobRepository
from app.repositories.rule_repository import RuleRepository
from app.repositories.rule_set_repository import RuleSetRepository

logger = get_logger(__name__)
settings = get_settings()


class RuleService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._ingest_repo = IngestJobRepository(db)
        self._rule_set_repo = RuleSetRepository(db)
        self._rule_repo = RuleRepository(db)
        self._extractor = RuleExtractor()

    # ── 룰 후보 추출 ────────────────────────────────────────────

    def extract_candidates(self, job_id: uuid.UUID) -> dict:
        """
        structured/ 에서 룰 후보를 추출하여 rules_candidate/ 에 저장.

        Returns:
            {"job_id": str, "total_candidates": int, "output_dir": str, "errors": [...]}
        """
        struct_dir = settings.STRUCTURED_DIR / str(job_id)
        if not struct_dir.exists():
            raise FileNotFoundError(
                f"구조화 결과 없음: {struct_dir}. 먼저 'structure parse'를 실행하세요."
            )

        part_files = sorted(struct_dir.glob("part_*.json"))
        if not part_files:
            raise FileNotFoundError(f"part 파일 없음: {struct_dir}")

        all_candidates: list[dict] = []
        errors: list[dict] = []

        for pf in part_files:
            part_data = json.loads(pf.read_text(encoding="utf-8"))
            try:
                candidates = self._extractor.extract(part_data)
                all_candidates.extend(candidates)
                logger.info(
                    "rule_service.part_extracted",
                    part=part_data.get("part_number"),
                    count=len(candidates),
                )
            except Exception as exc:
                errors.append({"file": str(pf), "error": str(exc)})
                logger.error(
                    "rule_service.part_extract_failed",
                    file=str(pf),
                    error=str(exc),
                )

        # rules_candidate/ 저장
        settings.ensure_dirs()
        out_dir = settings.RULES_CANDIDATE_DIR / str(job_id)
        out_dir.mkdir(parents=True, exist_ok=True)

        out_file = out_dir / "candidates.json"
        out_file.write_text(
            json.dumps(all_candidates, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        summary = {
            "job_id": str(job_id),
            "total_candidates": len(all_candidates),
            "error_count": len(errors),
            "output_dir": str(out_dir),
            "errors": errors,
        }
        (out_dir / "_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        if errors:
            logger.warning(
                "rule_service.extract_partial_errors",
                job_id=str(job_id),
                errors=len(errors),
            )
        logger.info(
            "rule_service.extract_completed",
            job_id=str(job_id),
            total=len(all_candidates),
        )
        return summary

    # ── Pydantic 검증 ────────────────────────────────────────────

    def validate_candidates(self, job_id: uuid.UUID) -> dict:
        """
        rules_candidate/ 의 후보를 Pydantic으로 검증하고 결과를 저장.

        Returns:
            {"valid": int, "invalid": int, "errors": [...]}
        """
        candidate_dir = settings.RULES_CANDIDATE_DIR / str(job_id)
        candidates_file = candidate_dir / "candidates.json"
        if not candidates_file.exists():
            raise FileNotFoundError(
                f"후보 파일 없음: {candidates_file}. 먼저 'rules extract'를 실행하세요."
            )

        job = self._ingest_repo.get_by_id(job_id)
        if job is None:
            raise ValueError(f"IngestJob({job_id}) not found")

        candidates = json.loads(candidates_file.read_text(encoding="utf-8"))
        valid: list[dict] = []
        invalid: list[dict] = []

        # 임시 rule_set_id (검증용)
        dummy_id = uuid.uuid4()

        for i, raw in enumerate(candidates):
            try:
                raw_with_set = {**raw, "rule_set_id": str(dummy_id)}
                validated = RuleCreate.model_validate(raw_with_set)
                # 추출 단계 강제값 확인
                assert validated.auto_apply is False, "auto_apply must be false"
                assert validated.needs_review is True, "needs_review must be true"
                valid.append(validated.model_dump(mode="json"))
            except (ValidationError, AssertionError, Exception) as exc:
                invalid.append({"index": i, "raw": raw, "error": str(exc)})
                logger.error(
                    "rule_service.validation_failed",
                    index=i,
                    error=str(exc),
                )

        # 검증 결과 저장
        (candidate_dir / "validated.json").write_text(
            json.dumps(valid, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (candidate_dir / "validation_errors.json").write_text(
            json.dumps(invalid, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        summary = {
            "job_id": str(job_id),
            "total": len(candidates),
            "valid": len(valid),
            "invalid": len(invalid),
            "errors": invalid,
        }
        logger.info(
            "rule_service.validation_completed",
            job_id=str(job_id),
            valid=len(valid),
            invalid=len(invalid),
        )
        return summary

    # ── DB 적재 (idempotent) ─────────────────────────────────────

    def load_to_db(self, job_id: uuid.UUID) -> dict:
        """
        rules_reviewed/ 또는 rules_candidate/ 의 validated.json을
        PostgreSQL에 idempotent하게 적재한다.

        wrong_pattern + rule_set_id 조합이 이미 존재하면 SKIP.

        Returns:
            {"created": int, "skipped": int, "failed": int}
        """
        # 감수 결과 우선, 없으면 candidate validated 사용
        reviewed_dir = settings.RULES_REVIEWED_DIR / str(job_id)
        candidate_dir = settings.RULES_CANDIDATE_DIR / str(job_id)

        if (reviewed_dir / "reviewed.json").exists():
            source_file = reviewed_dir / "reviewed.json"
            logger.info("load_db.using_reviewed", path=str(source_file))
        elif (candidate_dir / "validated.json").exists():
            source_file = candidate_dir / "validated.json"
            logger.info("load_db.using_validated", path=str(source_file))
        else:
            raise FileNotFoundError(
                "로드할 파일 없음. 먼저 'rules validate' 또는 'review apply'를 실행하세요."
            )

        job = self._ingest_repo.get_by_id(job_id)
        if job is None:
            raise ValueError(f"IngestJob({job_id}) not found")

        rules_data = json.loads(source_file.read_text(encoding="utf-8"))

        # category별 RuleSet 확보 (없으면 생성)
        rule_set_map: dict[str, RuleSet] = {}
        for rd in rules_data:
            category = rd["category"]
            if category not in rule_set_map:
                existing_sets = self._rule_set_repo.list(
                    category=None, is_active=None, offset=0, limit=1000
                )
                match = next(
                    (s for s in existing_sets
                     if s.ingest_job_id == job_id and s.category.value == category),
                    None,
                )
                if match:
                    rule_set_map[category] = match
                else:
                    part_map = {
                        "legal_writing_convention": 1,
                        "punctuation": 2,
                        "spelling_spacing": 3,
                        "term_purification": 4,
                    }
                    part_name_map = {
                        "legal_writing_convention": "1부 법률 문장 관행",
                        "punctuation": "2부 문장 부호",
                        "spelling_spacing": "3부 맞춤법·띄어쓰기",
                        "term_purification": "4부 법률 용어 순화",
                    }
                    from app.models.rule import RuleCategoryEnum
                    new_set = RuleSet(
                        id=uuid.uuid4(),
                        ingest_job_id=job_id,
                        name=part_name_map[category],
                        category=RuleCategoryEnum(category),
                        version="1.0.0",
                        is_active=False,
                        source_part=part_map[category],
                    )
                    new_set = self._rule_set_repo.create(new_set)
                    rule_set_map[category] = new_set

        created = skipped = failed = 0

        for rd in rules_data:
            try:
                rule_set = rule_set_map[rd["category"]]
                existing = self._rule_repo.get_by_wrong_pattern(
                    wrong_pattern=rd["wrong_pattern"],
                    rule_set_id=rule_set.id,
                )
                if existing is not None:
                    skipped += 1
                    continue

                from app.models.rule import (
                    RuleActionTypeEnum,
                    RuleCategoryEnum,
                    RuleConfidenceEnum,
                    RuleExampleKindEnum,
                    RulePatternKindEnum,
                    RuleScopeEnum,
                )
                rule = Rule(
                    id=uuid.uuid4(),
                    rule_set_id=rule_set.id,
                    rule_type=RuleActionTypeEnum(rd["rule_type"]),
                    scope=RuleScopeEnum(rd.get("scope", "global")),
                    category=RuleCategoryEnum(rd["category"]),
                    pattern_kind=RulePatternKindEnum(rd.get("pattern_kind", "exact")),
                    wrong_pattern=rd["wrong_pattern"],
                    right_pattern=rd.get("right_pattern"),
                    description=rd["description"],
                    rationale=rd.get("rationale"),
                    source_page=rd["source_page"],
                    source_section=rd.get("source_section"),
                    source_item_id=rd.get("source_item_id"),
                    priority=100,  # 추출 단계 기본값 고정
                    confidence=RuleConfidenceEnum(rd.get("confidence", "medium")),
                    auto_apply=False,   # 강제
                    needs_review=True,  # 강제
                    is_active=False,
                    hanja_preserved=rd.get("hanja_preserved", False),
                )
                self._rule_repo.create(rule)

                # 예문
                for ex in rd.get("examples", []):
                    self._db.add(RuleExample(
                        rule_id=rule.id,
                        kind=RuleExampleKindEnum(ex["kind"]),
                        text=ex["text"],
                        source_page=ex["source_page"],
                        display_order=ex.get("display_order", 0),
                    ))

                # 예외
                for exc_data in rd.get("exceptions", []):
                    self._db.add(RuleException(
                        rule_id=rule.id,
                        exception_pattern=exc_data["exception_pattern"],
                        description=exc_data["description"],
                        source_page=exc_data["source_page"],
                    ))

                # 동의어
                for syn in rd.get("synonyms", []):
                    self._db.add(RuleSynonym(
                        rule_id=rule.id,
                        synonym=syn["synonym"],
                        source_page=syn["source_page"],
                    ))

                # 감사 로그
                self._db.add(RuleAuditLog(
                    rule_id=rule.id,
                    change_kind=RuleAuditChangeKindEnum.created,
                    after_json=rd,
                    changed_by="pipeline",
                    change_reason="auto-extracted from court spelling manual",
                ))

                created += 1

            except Exception as exc:
                failed += 1
                logger.error(
                    "load_db.rule_failed",
                    wrong_pattern=rd.get("wrong_pattern"),
                    error=str(exc),
                )

        self._db.commit()
        result = {
            "job_id": str(job_id),
            "created": created,
            "skipped": skipped,
            "failed": failed,
        }
        logger.info("load_db.completed", **result)
        return result
