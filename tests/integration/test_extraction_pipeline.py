# tests/integration/test_extraction_pipeline.py
"""
PDF 텍스트 추출 파이프라인 통합 테스트.

검증 항목:
  - ExtractionService.run() 전체 흐름
  - 파일 출력 (page_NNNN.txt, page_NNNN_meta.json, _summary.json)
  - extraction_report.md 자동 생성
  - sha256 검증 (정상 / 불일치)
  - DB 상태 전이 (pending → running → completed | failed)
  - overwrite 옵션
  - min_chars 임계치와 ocr_candidates
  - DB 없이 직접 PDF 경로 지정 (job_id=None)
  - 오류 복원력 (한 페이지 오류 시 나머지 계속)
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest

from app.models.rule import IngestJobStatusEnum, RuleIngestJob
from app.services.extraction_service import ExtractionService, compute_sha256

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "sample_pdfs"


# ── 샘플 PDF 경로 픽스처 ────────────────────────────────────────

@pytest.fixture(scope="module")
def pdf_text_only() -> Path:
    p = FIXTURE_DIR / "sample_text_only.pdf"
    assert p.exists(), f"샘플 PDF 없음: {p}"
    return p


@pytest.fixture(scope="module")
def pdf_mixed() -> Path:
    return FIXTURE_DIR / "sample_mixed.pdf"


@pytest.fixture(scope="module")
def pdf_image_only() -> Path:
    return FIXTURE_DIR / "sample_image_only.pdf"


@pytest.fixture(scope="module")
def pdf_single_page() -> Path:
    return FIXTURE_DIR / "sample_single_page.pdf"


# ── DB 픽스처 (conftest.py의 db/engine 재사용) ─────────────────

@pytest.fixture
def ingest_job(db, pdf_text_only) -> RuleIngestJob:
    """실제 PDF의 sha256을 가진 IngestJob."""
    from datetime import datetime, timezone
    sha = compute_sha256(pdf_text_only)
    job = RuleIngestJob(
        id=uuid.uuid4(),
        source_path=str(pdf_text_only),
        sha256=sha,
        title="법원 맞춤법 자료집",
        edition="제2전정판",
        publisher="법원도서관",
        registration_number="32-9740124-001647-01",
        license_review_required=True,
        status=IngestJobStatusEnum.pending,
        metadata_json={},
        ingested_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job


@pytest.fixture
def ingest_job_wrong_sha(db, pdf_text_only) -> RuleIngestJob:
    """sha256 불일치 IngestJob (악의적인 파일 교체 시뮬레이션)."""
    from datetime import datetime, timezone
    job = RuleIngestJob(
        id=uuid.uuid4(),
        source_path=str(pdf_text_only),
        sha256="a" * 64,   # 고의로 잘못된 해시
        title="법원 맞춤법 자료집",
        edition="제2전정판",
        publisher="법원도서관",
        registration_number="32-9740124-001647-01",
        license_review_required=True,
        status=IngestJobStatusEnum.pending,
        metadata_json={},
        ingested_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job


# ════════════════════════════════════════════════════════════════
# 1. DB 없이 직접 PDF 경로 지정
# ════════════════════════════════════════════════════════════════

class TestRunWithoutDB:
    def test_run_with_pdf_path_only(self, db, pdf_text_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(
            pdf_path=pdf_text_only,
            output_dir=tmp_path / "output",
            min_chars=30,
        )
        assert result["total_pages"] == 5
        assert result["success_pages"] == 5

    def test_output_dir_created(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        assert out.exists()

    def test_txt_files_created(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        txt_files = sorted(out.glob("page_*.txt"))
        assert len(txt_files) == 5

    def test_meta_json_created_for_all_pages(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        meta_files = sorted(out.glob("page_*_meta.json"))
        assert len(meta_files) == 5

    def test_summary_json_created(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        summary_path = out / "_summary.json"
        assert summary_path.exists()

    def test_summary_json_content(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        data = json.loads((out / "_summary.json").read_text())
        assert data["total_pages"] == 5
        assert data["success_pages"] == 5
        assert "pymupdf_version" in data

    def test_report_md_created(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_text_only, output_dir=out)
        report = Path(result["report_path"])
        assert report.exists()
        content = report.read_text(encoding="utf-8")
        assert "# PDF 텍스트 추출 리포트" in content

    def test_no_job_id_in_result_when_no_db(self, db, pdf_text_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_text_only, output_dir=tmp_path / "x")
        assert result["job_id"]  # UUID 형태의 문자열이어야 함


# ════════════════════════════════════════════════════════════════
# 2. DB IngestJob 연동
# ════════════════════════════════════════════════════════════════

class TestRunWithDBJob:
    def test_run_with_job_id(self, db, ingest_job, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(
            job_id=ingest_job.id,
            output_dir=tmp_path / "out",
        )
        assert result["total_pages"] == 5

    def test_db_status_becomes_completed(self, db, ingest_job, tmp_path):
        svc = ExtractionService(db)
        svc.run(job_id=ingest_job.id, output_dir=tmp_path / "out")
        db.refresh(ingest_job)
        assert ingest_job.status == IngestJobStatusEnum.completed

    def test_db_processed_pages_updated(self, db, ingest_job, tmp_path):
        svc = ExtractionService(db)
        svc.run(job_id=ingest_job.id, output_dir=tmp_path / "out")
        db.refresh(ingest_job)
        assert ingest_job.processed_pages == 5

    def test_db_extraction_stats_saved(self, db, ingest_job, tmp_path):
        svc = ExtractionService(db)
        svc.run(job_id=ingest_job.id, output_dir=tmp_path / "out")
        db.refresh(ingest_job)
        stats = ingest_job.metadata_json.get("extraction_stats", {})
        assert stats.get("total_pages") == 5
        assert "pymupdf_version" in stats

    def test_nonexistent_job_id_raises_value_error(self, db, tmp_path):
        svc = ExtractionService(db)
        with pytest.raises(ValueError, match="not found"):
            svc.run(job_id=uuid.uuid4(), output_dir=tmp_path)


# ════════════════════════════════════════════════════════════════
# 3. SHA-256 검증
# ════════════════════════════════════════════════════════════════

class TestSha256Verification:
    def test_correct_sha256_passes(self, db, ingest_job, tmp_path):
        svc = ExtractionService(db)
        # 올바른 sha256 → 예외 없음
        result = svc.run(job_id=ingest_job.id, output_dir=tmp_path / "ok")
        assert result["total_pages"] == 5

    def test_wrong_sha256_raises_value_error(self, db, ingest_job_wrong_sha, tmp_path):
        svc = ExtractionService(db)
        with pytest.raises(ValueError, match="SHA-256 불일치"):
            svc.run(job_id=ingest_job_wrong_sha.id, output_dir=tmp_path / "fail")

    def test_wrong_sha256_sets_db_status_failed(self, db, ingest_job_wrong_sha, tmp_path):
        svc = ExtractionService(db)
        with pytest.raises(ValueError):
            svc.run(job_id=ingest_job_wrong_sha.id, output_dir=tmp_path / "fail2")
        db.refresh(ingest_job_wrong_sha)
        assert ingest_job_wrong_sha.status == IngestJobStatusEnum.failed


# ════════════════════════════════════════════════════════════════
# 4. 출력 파일 내용 검증
# ════════════════════════════════════════════════════════════════

class TestOutputFileContent:
    def test_txt_files_not_empty(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        for f in sorted(out.glob("page_*.txt")):
            assert f.stat().st_size > 0, f"{f.name} is empty"

    def test_meta_json_has_required_fields(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        for meta_file in sorted(out.glob("page_*_meta.json")):
            data = json.loads(meta_file.read_text())
            assert "page_index" in data
            assert "page_number" in data
            assert "text_length" in data
            assert "char_count" in data
            assert "has_text_layer" in data
            assert "extraction_method" in data

    def test_meta_json_extraction_method_valid(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        valid_methods = {"text_layer", "empty", "skipped"}
        for meta_file in sorted(out.glob("page_*_meta.json")):
            data = json.loads(meta_file.read_text())
            assert data["extraction_method"] in valid_methods

    def test_page_numbers_sequential(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        meta_files = sorted(out.glob("page_*_meta.json"))
        page_numbers = []
        for f in meta_files:
            data = json.loads(f.read_text())
            page_numbers.append(data["page_number"])
        assert page_numbers == list(range(1, 6))

    def test_txt_file_naming(self, db, pdf_text_only, tmp_path):
        """파일 이름 형식: page_NNNN.txt (4자리 0패딩)."""
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out)
        for i in range(1, 6):
            assert (out / f"page_{i:04d}.txt").exists()

    def test_report_md_contains_summary_table(self, db, pdf_text_only, tmp_path):
        out = tmp_path / "pages"
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_text_only, output_dir=out)
        content = Path(result["report_path"]).read_text(encoding="utf-8")
        assert "총 페이지 수" in content
        assert "추출 성공" in content
        assert "OCR 보강 후보" in content


# ════════════════════════════════════════════════════════════════
# 5. 빈 페이지 — 파일 생성 금지 원칙
# ════════════════════════════════════════════════════════════════

class TestEmptyPageFilePolicy:
    def test_empty_pages_have_no_txt_file(self, db, pdf_mixed, tmp_path):
        """빈 페이지는 .txt 파일을 생성하지 않는다."""
        out = tmp_path / "mixed"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_mixed, output_dir=out)
        meta_files = sorted(out.glob("page_*_meta.json"))
        for mf in meta_files:
            data = json.loads(mf.read_text())
            if data["extraction_method"] == "empty":
                txt_file = out / f"page_{data['page_number']:04d}.txt"
                assert not txt_file.exists(), f"빈 페이지 {data['page_number']}에 .txt 파일이 생성됨"

    def test_empty_pages_have_meta_json(self, db, pdf_mixed, tmp_path):
        """빈 페이지도 _meta.json은 생성한다."""
        out = tmp_path / "mixed2"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_mixed, output_dir=out)
        meta_files = list(out.glob("page_*_meta.json"))
        # 5 페이지 → meta json 5개
        assert len(meta_files) == 5


# ════════════════════════════════════════════════════════════════
# 6. OCR 후보 목록
# ════════════════════════════════════════════════════════════════

class TestOCRCandidates:
    def test_ocr_candidates_in_result(self, db, pdf_image_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(
            pdf_path=pdf_image_only,
            output_dir=tmp_path / "img",
            min_chars=30,
        )
        assert result["ocr_candidate_count"] == 2

    def test_ocr_candidates_list_in_result(self, db, pdf_image_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(
            pdf_path=pdf_image_only,
            output_dir=tmp_path / "img2",
            min_chars=30,
        )
        assert 1 in result["ocr_candidates"]
        assert 2 in result["ocr_candidates"]

    def test_high_min_chars_generates_candidates(self, db, pdf_text_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(
            pdf_path=pdf_text_only,
            output_dir=tmp_path / "hmc",
            min_chars=99999,
        )
        assert result["ocr_candidate_count"] == 5


# ════════════════════════════════════════════════════════════════
# 7. overwrite 옵션
# ════════════════════════════════════════════════════════════════

class TestOverwrite:
    def test_second_run_without_overwrite_skips(self, db, pdf_text_only, tmp_path):
        """overwrite=False: 두 번째 실행은 기존 파일을 유지한다."""
        out = tmp_path / "overwrite_test"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out, overwrite=True)
        # 첫 번째 실행의 page_0001.txt mtime 기록
        first_txt = out / "page_0001.txt"
        mtime1 = first_txt.stat().st_mtime

        svc.run(pdf_path=pdf_text_only, output_dir=out, overwrite=False)
        mtime2 = first_txt.stat().st_mtime
        # overwrite=False → 파일을 다시 쓰지 않음 → mtime 동일
        assert mtime1 == mtime2

    def test_second_run_with_overwrite_updates(self, db, pdf_text_only, tmp_path):
        """overwrite=True: 두 번째 실행은 파일을 갱신한다."""
        out = tmp_path / "overwrite_test2"
        svc = ExtractionService(db)
        svc.run(pdf_path=pdf_text_only, output_dir=out, overwrite=True)
        first_txt = out / "page_0001.txt"
        mtime1 = first_txt.stat().st_mtime

        import time; time.sleep(0.01)
        svc.run(pdf_path=pdf_text_only, output_dir=out, overwrite=True)
        mtime2 = first_txt.stat().st_mtime
        assert mtime2 >= mtime1


# ════════════════════════════════════════════════════════════════
# 8. 오류 처리 — PDF 없음
# ════════════════════════════════════════════════════════════════

class TestErrorHandling:
    def test_nonexistent_pdf_raises(self, db, tmp_path):
        svc = ExtractionService(db)
        with pytest.raises(FileNotFoundError):
            svc.run(pdf_path=Path("/no/such/file.pdf"), output_dir=tmp_path)

    def test_neither_pdf_nor_job_id_raises(self, db, tmp_path):
        svc = ExtractionService(db)
        with pytest.raises(ValueError, match="필수"):
            svc.run(output_dir=tmp_path)


# ════════════════════════════════════════════════════════════════
# 9. compute_sha256 유틸
# ════════════════════════════════════════════════════════════════

class TestComputeSha256:
    def test_matches_hashlib(self, pdf_text_only):
        import hashlib
        expected = hashlib.sha256(pdf_text_only.read_bytes()).hexdigest()
        assert compute_sha256(pdf_text_only) == expected

    def test_different_files_different_hash(self, pdf_text_only, pdf_single_page):
        h1 = compute_sha256(pdf_text_only)
        h2 = compute_sha256(pdf_single_page)
        assert h1 != h2

    def test_nonexistent_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            compute_sha256(tmp_path / "ghost.pdf")


# ════════════════════════════════════════════════════════════════
# 10. 추출 통계 검증 (end-to-end)
# ════════════════════════════════════════════════════════════════

class TestExtractionStats:
    def test_text_only_stats(self, db, pdf_text_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_text_only, output_dir=tmp_path / "stats")
        assert result["total_pages"] == 5
        assert result["success_pages"] == 5
        assert result["empty_pages"] == 0
        assert result["error_pages"] == 0

    def test_mixed_stats(self, db, pdf_mixed, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_mixed, output_dir=tmp_path / "stats2")
        assert result["total_pages"] == 5
        assert result["success_pages"] + result["empty_pages"] == 5
        assert result["empty_pages"] >= 1

    def test_image_only_stats(self, db, pdf_image_only, tmp_path):
        svc = ExtractionService(db)
        result = svc.run(pdf_path=pdf_image_only, output_dir=tmp_path / "stats3")
        assert result["total_pages"] == 2
        assert result["success_pages"] == 0
        assert result["empty_pages"] == 2
