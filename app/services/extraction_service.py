# app/services/extraction_service.py
"""
텍스트 추출 서비스.

처리 흐름:
  1. metadata.json 에서 source_pdf 경로 + sha256 읽기
  2. 실제 파일 sha256 검증
  3. PDFParser로 페이지 단위 텍스트 추출
  4. text/<job_id>/page_NNNN.txt 저장 (페이지별)
  5. text/<job_id>/page_NNNN_meta.json 저장 (페이지별 메타)
  6. _summary.json 저장
  7. extraction_report.md 자동 생성
  8. rule_ingest_jobs 상태 갱신 (running → completed|failed)
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.rule import IngestJobStatusEnum
from app.parsers.pdf_parser import ExtractionSummary, PDFParser
from app.repositories.ingest_job_repository import IngestJobRepository

logger = get_logger(__name__)
settings = get_settings()


# ── SHA-256 유틸 ────────────────────────────────────────────────

def compute_sha256(path: Path, chunk_size: int = 65_536) -> str:
    """파일 SHA-256 해시를 계산한다."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


# ── 추출 서비스 ─────────────────────────────────────────────────

class ExtractionService:
    """
    PDF 텍스트 추출 서비스.

    CLI → ExtractionService.run() → PDFParser → 파일 저장 → DB 갱신
    """

    def __init__(self, db: Session) -> None:
        self._db = db
        self._repo = IngestJobRepository(db)
        self._parser = PDFParser()

    # ── 공개 API ────────────────────────────────────────────────

    def run(
        self,
        *,
        pdf_path: Path | None = None,
        job_id: uuid.UUID | None = None,
        output_dir: Path | None = None,
        min_chars: int = 30,
        overwrite: bool = False,
    ) -> dict[str, Any]:
        """
        PDF 텍스트 추출 실행.

        Args:
            pdf_path:   추출할 PDF 경로. None이면 job_id의 source_path 사용.
            job_id:     DB에서 IngestJob을 찾을 UUID.
            output_dir: 출력 디렉터리. None이면 settings.TEXT_DIR/<job_id>.
            min_chars:  OCR 보강 후보 임계치 (기본 30).
            overwrite:  기존 결과 덮어쓰기 여부.

        Returns:
            {
                "job_id": str,
                "pdf_path": str,
                "total_pages": int,
                "success_pages": int,
                "empty_pages": int,
                "error_pages": int,
                "ocr_candidate_count": int,
                "ocr_candidates": list[int],
                "output_dir": str,
                "report_path": str,
            }

        Raises:
            ValueError:       job_id 없음, 또는 sha256 불일치
            FileNotFoundError: PDF 파일 없음
            RuntimeError:     PDF 열기 실패
        """
        settings.ensure_dirs()

        # ── 1. PDF 경로·Job 확인 ────────────────────────────────
        pdf_path, job = self._resolve_pdf_and_job(pdf_path, job_id)

        # effective_job_id는 SHA-256 검증 전에 확정 (오류 기록용)
        effective_job_id = job.id if job is not None else uuid.uuid4()

        # ── 2. SHA-256 검증 (실패 시 DB 상태 failed로 갱신) ──────
        if job is not None:
            try:
                self._verify_sha256(pdf_path, job.sha256)
            except ValueError as sha_exc:
                self._repo.update_status(
                    effective_job_id,
                    IngestJobStatusEnum.failed,
                    error_message=str(sha_exc),
                )
                self._db.commit()
                raise

        # ── 3. 출력 디렉터리 결정 ────────────────────────────────
        out_dir = output_dir or (settings.TEXT_DIR / str(effective_job_id))

        if out_dir.exists() and not overwrite:
            existing = list(out_dir.glob("page_*.txt"))
            if existing:
                logger.info(
                    "extraction.skip_existing",
                    job_id=str(effective_job_id),
                    existing_count=len(existing),
                )

        out_dir.mkdir(parents=True, exist_ok=True)

        # ── 4. DB 상태: running ──────────────────────────────────
        if job is not None:
            self._repo.update_status(effective_job_id, IngestJobStatusEnum.running)
            self._db.commit()

        logger.info(
            "extraction.start",
            job_id=str(effective_job_id),
            pdf=str(pdf_path),
            min_chars=min_chars,
        )

        try:
            # ── 5. 추출 실행 ─────────────────────────────────────
            summary: ExtractionSummary = self._parser.extract(pdf_path, min_chars=min_chars)

            # ── 6. 파일 저장 ─────────────────────────────────────
            self._save_pages(summary, out_dir, overwrite)

            # ── 7. _summary.json 저장 ────────────────────────────
            summary_dict = self._build_summary_dict(summary, effective_job_id, out_dir)
            (out_dir / "_summary.json").write_text(
                json.dumps(summary_dict, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            # ── 8. extraction_report.md 생성 ─────────────────────
            report_path = self._write_report(summary, effective_job_id, out_dir)

            # ── 9. DB 상태: completed ────────────────────────────
            if job is not None:
                stats: dict[str, Any] = {
                    "total_pages": summary.total_pages,
                    "success_pages": summary.success_pages,
                    "empty_pages": summary.empty_pages,
                    "error_pages": summary.error_pages,
                    "ocr_candidates": summary.ocr_candidates,
                    "min_chars": min_chars,
                    "pymupdf_version": summary.pymupdf_version,
                }
                self._repo.update_status(
                    effective_job_id,
                    IngestJobStatusEnum.completed,
                    processed_pages=summary.total_pages,
                )
                # stats는 metadata_json에 병합
                if job.metadata_json is None:
                    job.metadata_json = {}
                job.metadata_json = {**job.metadata_json, "extraction_stats": stats}
                self._db.commit()

            logger.info(
                "extraction.completed",
                job_id=str(effective_job_id),
                total=summary.total_pages,
                success=summary.success_pages,
                empty=summary.empty_pages,
                ocr_candidates=len(summary.ocr_candidates),
            )

            return {
                "job_id": str(effective_job_id),
                "pdf_path": str(pdf_path),
                "total_pages": summary.total_pages,
                "success_pages": summary.success_pages,
                "empty_pages": summary.empty_pages,
                "error_pages": summary.error_pages,
                "ocr_candidate_count": len(summary.ocr_candidates),
                "ocr_candidates": summary.ocr_candidates,
                "output_dir": str(out_dir),
                "report_path": str(report_path),
            }

        except Exception as exc:
            if job is not None:
                self._repo.update_status(
                    effective_job_id,
                    IngestJobStatusEnum.failed,
                    error_message=str(exc),
                )
                self._db.commit()
            logger.error(
                "extraction.failed",
                job_id=str(effective_job_id),
                error=str(exc),
            )
            raise

    # ── 하위 호환 메서드 (기존 CLI 연동) ────────────────────────

    def extract_text(
        self,
        job_id: uuid.UUID,
        use_ocr: bool = False,
        ocr_min_text_len: int = 50,
    ) -> dict:
        """기존 extract_cmd.py 호환 인터페이스."""
        result = self.run(job_id=job_id, min_chars=ocr_min_text_len)
        # 기존 반환 형식 유지
        return {
            "job_id": result["job_id"],
            "total_pages": result["total_pages"],
            "output_dir": result["output_dir"],
            "use_ocr": use_ocr,
        }

    # ── 내부 메서드 ─────────────────────────────────────────────

    def _resolve_pdf_and_job(
        self,
        pdf_path: Path | None,
        job_id: uuid.UUID | None,
    ):
        """PDF 경로와 IngestJob을 확인한다."""
        from app.models.rule import RuleIngestJob

        job: RuleIngestJob | None = None

        if job_id is not None:
            job = self._repo.get_by_id(job_id)
            if job is None:
                raise ValueError(f"IngestJob({job_id}) not found")

            if pdf_path is None:
                # metadata_json.source_pdf 우선, 없으면 source_path
                meta = job.metadata_json or {}
                src = meta.get("source_pdf") or job.source_path
                pdf_path = Path(src)

        if pdf_path is None:
            raise ValueError("pdf_path 또는 job_id 중 하나는 필수입니다")

        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF 파일 없음: {pdf_path}")

        return pdf_path, job

    def _verify_sha256(self, pdf_path: Path, expected: str) -> None:
        """실제 파일 해시와 DB 기록 해시를 비교한다."""
        actual = compute_sha256(pdf_path)
        if actual != expected:
            raise ValueError(
                f"SHA-256 불일치: 기록={expected[:16]}… 실제={actual[:16]}…\n"
                f"  파일: {pdf_path}"
            )
        logger.info("extraction.sha256_ok", path=str(pdf_path), hash=expected[:16])

    def _save_pages(
        self,
        summary: ExtractionSummary,
        out_dir: Path,
        overwrite: bool,
    ) -> None:
        """페이지별 .txt 와 _meta.json 을 저장한다."""
        for page in summary.pages:
            pn = page.page_number
            txt_path = out_dir / f"page_{pn:04d}.txt"
            meta_path = out_dir / f"page_{pn:04d}_meta.json"

            if txt_path.exists() and not overwrite:
                logger.debug("extraction.skip_page", page=pn, reason="exists")
                continue

            # 텍스트 파일 (빈 페이지도 빈 파일 없이 meta만 기록)
            if page.has_text_layer and page.text:
                txt_path.write_text(page.text, encoding="utf-8")
            elif page.extraction_method == "skipped":
                # 오류 페이지: .txt 없음, meta에 error 기록
                pass
            # empty 페이지: .txt 없음 (빈 파일 생성 금지 — 원칙)

            # 메타데이터 JSON (모든 페이지)
            meta = {
                "page_index": page.page_index,
                "page_number": page.page_number,
                "text_length": page.text_length,
                "char_count": page.char_count,
                "has_text_layer": page.has_text_layer,
                "extraction_method": page.extraction_method,
                "block_count": page.block_count,
                "error": page.error,
            }
            meta_path.write_text(
                json.dumps(meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

    def _build_summary_dict(
        self,
        summary: ExtractionSummary,
        job_id: uuid.UUID,
        out_dir: Path,
    ) -> dict:
        return {
            "job_id": str(job_id),
            "pdf_path": summary.pdf_path,
            "total_pages": summary.total_pages,
            "success_pages": summary.success_pages,
            "empty_pages": summary.empty_pages,
            "error_pages": summary.error_pages,
            "skipped_pages": summary.skipped_pages,
            "ocr_candidates": summary.ocr_candidates,
            "pymupdf_version": summary.pymupdf_version,
            "output_dir": str(out_dir),
            "extracted_at": datetime.now(timezone.utc).isoformat(),
        }

    def _write_report(
        self,
        summary: ExtractionSummary,
        job_id: uuid.UUID,
        out_dir: Path,
    ) -> Path:
        """extraction_report.md 를 생성하고 경로를 반환한다."""
        settings.ensure_dirs()
        report_path = settings.REPORTS_DIR / "extraction_report.md"

        # 텍스트 길이 분포
        lengths = [p.text_length for p in summary.pages]
        if lengths:
            avg_len = sum(lengths) / len(lengths)
            max_len = max(lengths)
            min_len = min(lengths)
            p50 = sorted(lengths)[len(lengths) // 2]
        else:
            avg_len = max_len = min_len = p50 = 0

        # OCR 후보 목록
        ocr_list = summary.ocr_candidates
        ocr_section = (
            "\n".join(f"  - 페이지 {pn}" for pn in ocr_list)
            if ocr_list
            else "  없음"
        )

        # 오류 페이지 목록
        error_pages = [p for p in summary.pages if p.error]
        error_section = (
            "\n".join(
                f"  - 페이지 {p.page_number}: `{p.error}`"
                for p in error_pages
            )
            if error_pages
            else "  없음"
        )

        # 길이 분포 히스토그램 (10구간)
        hist_lines = _make_histogram(lengths, bins=10)

        report = f"""# PDF 텍스트 추출 리포트

**생성 일시**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
**Job ID**: `{job_id}`
**PDF 경로**: `{summary.pdf_path}`

---

## 추출 요약

| 항목 | 값 |
|------|----|
| 총 페이지 수 | {summary.total_pages} |
| 추출 성공 (text_layer) | {summary.success_pages} |
| 빈 페이지 (empty) | {summary.empty_pages} |
| 오류 페이지 (skipped) | {summary.error_pages} |
| OCR 보강 후보 | {len(ocr_list)} |

---

## 텍스트 길이 분포

| 지표 | 값 |
|------|----|
| 평균 | {avg_len:.1f} chars |
| 중앙값 (p50) | {p50} chars |
| 최대 | {max_len} chars |
| 최소 | {min_len} chars |

```
{hist_lines}
```

---

## OCR 보강 후보 페이지 목록

(텍스트 길이 < 임계치 페이지)

{ocr_section}

---

## 오류 페이지

{error_section}

---

## 페이지별 상세

| 페이지 | 방법 | 텍스트 길이 | 블록 수 | OCR후보 |
|--------|------|------------|---------|---------|
{_page_table_rows(summary.pages, ocr_list)}

---

## 라이브러리 버전

| 라이브러리 | 버전 |
|-----------|------|
| PyMuPDF (fitz) | {summary.pymupdf_version} |

---

*이 리포트는 자동 생성됩니다. OCR 보강은 다음 단계(`extract text --ocr`)에서 진행합니다.*
"""

        report_path.write_text(report, encoding="utf-8")
        logger.info("extraction.report_written", path=str(report_path))
        return report_path


# ── 리포트 헬퍼 ─────────────────────────────────────────────────

def _make_histogram(values: list[int], bins: int = 10) -> str:
    """ASCII 히스토그램 생성."""
    if not values:
        return "(데이터 없음)"
    lo, hi = min(values), max(values)
    if lo == hi:
        return f"[{lo}~{hi}] {'█' * 20}  {len(values)}페이지"
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        idx = min(int((v - lo) / width), bins - 1)
        counts[idx] += 1
    max_count = max(counts) or 1
    bar_width = 30
    lines = []
    for i, cnt in enumerate(counts):
        lo_i = int(lo + i * width)
        hi_i = int(lo + (i + 1) * width)
        bar = "█" * int(cnt / max_count * bar_width)
        lines.append(f"{lo_i:>5}~{hi_i:<5} |{bar:<{bar_width}}| {cnt}")
    return "\n".join(lines)


def _page_table_rows(pages, ocr_candidates: list[int]) -> str:
    ocr_set = set(ocr_candidates)
    rows = []
    for p in pages:
        ocr_mark = "✓" if p.page_number in ocr_set else ""
        rows.append(
            f"| {p.page_number} | {p.extraction_method} "
            f"| {p.text_length} | {p.block_count} | {ocr_mark} |"
        )
    return "\n".join(rows)
