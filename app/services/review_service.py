# app/services/review_service.py
"""
감수용 시트 생성 및 감수 결과 반영 서비스.

처리 흐름:
  build: rules_candidate/validated.json → rules_reviewed/review_sheet.xlsx
  apply: rules_reviewed/review_sheet.xlsx → rules_reviewed/reviewed.json
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()

# 감수 시트 컬럼 정의
REVIEW_COLUMNS = [
    "index",
    "wrong_pattern",
    "right_pattern",
    "rule_type",
    "category",
    "description",
    "rationale",
    "source_page",
    "source_section",
    "confidence",
    "hanja_preserved",
    "reviewer_approved",     # 감수자 승인 (TRUE/FALSE)
    "reviewer_comment",      # 감수자 코멘트
    "reviewer_right_pattern",  # 감수자가 수정한 right_pattern
    "reviewer_description",  # 감수자가 수정한 description
]


class ReviewService:
    def __init__(self) -> None:
        pass

    def build_review_sheet(self, job_id: uuid.UUID) -> dict:
        """
        감수용 Excel 시트 생성.

        함수명: build_review_sheet
        인자: job_id (UUID)
        호출 service: ReviewService
        실행 예시: court-spelling review build <job_id>

        Args:
            job_id: 대상 IngestJob UUID

        Returns:
            {"output_path": str, "total_rules": int}
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
        except ImportError as exc:
            raise ImportError("openpyxl이 필요합니다: pip install openpyxl") from exc

        candidate_dir = settings.RULES_CANDIDATE_DIR / str(job_id)
        validated_file = candidate_dir / "validated.json"
        if not validated_file.exists():
            raise FileNotFoundError(
                f"validated.json 없음: {validated_file}. "
                "먼저 'rules validate'를 실행하세요."
            )

        rules = json.loads(validated_file.read_text(encoding="utf-8"))

        # Excel 생성
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "감수 시트"

        # 헤더 스타일
        header_fill = PatternFill("solid", fgColor="4472C4")
        header_font = Font(bold=True, color="FFFFFF")
        header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

        for col_idx, col_name in enumerate(REVIEW_COLUMNS, 1):
            cell = ws.cell(row=1, column=col_idx, value=col_name)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = header_align

        # 데이터 행
        for row_idx, rule in enumerate(rules, 2):
            ws.cell(row=row_idx, column=1, value=row_idx - 2)
            ws.cell(row=row_idx, column=2, value=rule.get("wrong_pattern", ""))
            ws.cell(row=row_idx, column=3, value=rule.get("right_pattern", ""))
            ws.cell(row=row_idx, column=4, value=rule.get("rule_type", ""))
            ws.cell(row=row_idx, column=5, value=rule.get("category", ""))
            ws.cell(row=row_idx, column=6, value=rule.get("description", ""))
            ws.cell(row=row_idx, column=7, value=rule.get("rationale", ""))
            ws.cell(row=row_idx, column=8, value=rule.get("source_page", ""))
            ws.cell(row=row_idx, column=9, value=rule.get("source_section", ""))
            ws.cell(row=row_idx, column=10, value=rule.get("confidence", ""))
            ws.cell(row=row_idx, column=11, value=rule.get("hanja_preserved", False))
            # 감수자 입력 컬럼 (기본값)
            ws.cell(row=row_idx, column=12, value="")  # reviewer_approved
            ws.cell(row=row_idx, column=13, value="")  # reviewer_comment
            ws.cell(row=row_idx, column=14, value="")  # reviewer_right_pattern
            ws.cell(row=row_idx, column=15, value="")  # reviewer_description

        # 컬럼 폭 조정
        col_widths = [8, 30, 30, 12, 28, 50, 50, 10, 20, 12, 14, 16, 40, 30, 50]
        for col_idx, width in enumerate(col_widths, 1):
            ws.column_dimensions[
                openpyxl.utils.get_column_letter(col_idx)
            ].width = width

        # 저장
        settings.ensure_dirs()
        reviewed_dir = settings.RULES_REVIEWED_DIR / str(job_id)
        reviewed_dir.mkdir(parents=True, exist_ok=True)
        out_path = reviewed_dir / "review_sheet.xlsx"
        wb.save(str(out_path))

        result = {
            "job_id": str(job_id),
            "output_path": str(out_path),
            "total_rules": len(rules),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        logger.info("review.sheet_built", **result)
        return result

    def apply_review(self, job_id: uuid.UUID, sheet_path: Path | None = None) -> dict:
        """
        감수 완료된 Excel 시트를 읽어 reviewed.json으로 저장.

        함수명: apply_review
        인자: job_id (UUID), sheet_path (선택 – 기본값: rules_reviewed/<job_id>/review_sheet.xlsx)
        호출 service: ReviewService
        실행 예시: court-spelling review apply <job_id>

        감수자가 reviewer_approved=TRUE로 표시한 룰만 포함.
        reviewer_right_pattern / reviewer_description 이 있으면 해당 값으로 덮어씀.

        Returns:
            {"approved": int, "rejected": int, "output_path": str}
        """
        try:
            import openpyxl
        except ImportError as exc:
            raise ImportError("openpyxl이 필요합니다: pip install openpyxl") from exc

        reviewed_dir = settings.RULES_REVIEWED_DIR / str(job_id)
        if sheet_path is None:
            sheet_path = reviewed_dir / "review_sheet.xlsx"

        if not sheet_path.exists():
            raise FileNotFoundError(
                f"감수 시트 없음: {sheet_path}. "
                "먼저 'review build'를 실행하고 감수자가 작성을 완료해야 합니다."
            )

        wb = openpyxl.load_workbook(str(sheet_path))
        ws = wb.active

        # 헤더 매핑
        headers = {
            cell.value: cell.column - 1
            for cell in ws[1]
            if cell.value
        }

        approved_rules: list[dict] = []
        rejected_count = 0

        candidate_dir = settings.RULES_CANDIDATE_DIR / str(job_id)
        validated_file = candidate_dir / "validated.json"
        original_rules: list[dict] = []
        if validated_file.exists():
            original_rules = json.loads(validated_file.read_text(encoding="utf-8"))

        for row in ws.iter_rows(min_row=2, values_only=True):
            idx = row[headers.get("index", 0)]
            approved = str(row[headers.get("reviewer_approved", 11)] or "").strip().upper()

            if approved != "TRUE":
                rejected_count += 1
                continue

            # 원본 룰 찾기
            if idx is not None and 0 <= int(idx) < len(original_rules):
                rule = dict(original_rules[int(idx)])
            else:
                continue

            # 감수자 수정 반영
            reviewer_right = row[headers.get("reviewer_right_pattern", 13)]
            reviewer_desc = row[headers.get("reviewer_description", 14)]
            reviewer_comment = row[headers.get("reviewer_comment", 12)]

            if reviewer_right:
                rule["right_pattern"] = str(reviewer_right).strip()
            if reviewer_desc:
                rule["description"] = str(reviewer_desc).strip()
            if reviewer_comment:
                rule["reviewer_comment"] = str(reviewer_comment).strip()

            # 감수 완료 표시 (auto_apply는 여전히 false 유지)
            rule["needs_review"] = False
            rule["auto_apply"] = False   # 감수 완료 후에도 auto_apply는 false 유지
            rule["reviewed_at"] = datetime.now(timezone.utc).isoformat()
            approved_rules.append(rule)

        # 저장
        reviewed_dir.mkdir(parents=True, exist_ok=True)
        out_path = reviewed_dir / "reviewed.json"
        out_path.write_text(
            json.dumps(approved_rules, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        result = {
            "job_id": str(job_id),
            "approved": len(approved_rules),
            "rejected": rejected_count,
            "output_path": str(out_path),
        }
        logger.info("review.applied", **result)
        return result
