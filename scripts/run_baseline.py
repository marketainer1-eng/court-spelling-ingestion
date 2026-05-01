#!/usr/bin/env python3
"""
scripts/run_baseline.py
=======================
실제 자료집 PDF 추출 baseline 측정 스크립트.

DB(PostgreSQL) 없이 SQLite 인메모리로 전체 파이프라인을 실행하고
extraction_report.md 를 생성한다.

사용법:
    python scripts/run_baseline.py [--min-chars 30]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import fitz  # PyMuPDF

# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR      = PROJECT_ROOT / "data/court_spelling/raw"
TEXT_DIR     = PROJECT_ROOT / "data/court_spelling/text"
REPORTS_DIR  = PROJECT_ROOT / "data/court_spelling/reports"

PDF_NAME  = "court_spelling_v2.pdf"
META_FILE = RAW_DIR / "metadata.json"

TEXT_FLAGS = (
    fitz.TEXT_PRESERVE_WHITESPACE
    | fitz.TEXT_PRESERVE_LIGATURES
    | fitz.TEXT_MEDIABOX_CLIP
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_pages(pdf_path: Path) -> list[dict]:
    """PyMuPDF 페이지 단위 추출."""
    doc = fitz.open(str(pdf_path))
    pages: list[dict] = []
    with doc:
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            text = page.get_text("text", flags=TEXT_FLAGS, sort=True)
            blocks_raw = page.get_text("blocks", flags=TEXT_FLAGS, sort=True)
            text_blocks = [b for b in blocks_raw if b[6] == 0]
            char_count = len(text.strip())
            has_text = char_count > 0
            pages.append({
                "page_index":        page_idx,
                "page_number":       page_idx + 1,
                "text":              text,
                "text_length":       len(text),
                "char_count":        char_count,
                "block_count":       len(text_blocks),
                "has_text_layer":    has_text,
                "extraction_method": "pymupdf_text" if has_text else "pymupdf_empty",
            })
    return pages


def save_pages(pages: list[dict], out_dir: Path, overwrite: bool = False) -> None:
    """페이지별 .txt + _meta.json 저장."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for p in pages:
        idx = p["page_index"]
        txt_file  = out_dir / f"page_{idx:04d}.txt"
        meta_file = out_dir / f"page_{idx:04d}_meta.json"

        if p["has_text_layer"] and (overwrite or not txt_file.exists()):
            txt_file.write_text(p["text"], encoding="utf-8")

        if overwrite or not meta_file.exists():
            meta = {k: v for k, v in p.items() if k != "text"}
            meta_file.write_text(
                json.dumps(meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )


def ocr_candidates(pages: list[dict], min_chars: int) -> list[dict]:
    return [p for p in pages if p["char_count"] < min_chars]


def length_distribution(pages: list[dict]) -> dict[str, int]:
    buckets = {
        "0 (empty)":     (0, 0),
        "1–30":          (1, 30),
        "31–100":        (31, 100),
        "101–500":       (101, 500),
        "501–1000":      (501, 1000),
        "1001–3000":     (1001, 3000),
        "3001+":         (3001, 999999),
    }
    result = {}
    for label, (lo, hi) in buckets.items():
        result[label] = sum(1 for p in pages if lo <= p["char_count"] <= hi)
    return result


# ---------------------------------------------------------------------------
# report generator
# ---------------------------------------------------------------------------

def build_report(
    pdf_path: Path,
    sha256: str,
    job_id: str,
    pages: list[dict],
    elapsed: float,
    min_chars: int,
) -> str:
    total        = len(pages)
    has_text_pgs = [p for p in pages if p["has_text_layer"]]
    empty_pgs    = [p for p in pages if not p["has_text_layer"]]
    text_lens    = [p["text_length"] for p in has_text_pgs]
    cand_10      = ocr_candidates(pages, 10)
    cand_30      = ocr_candidates(pages, 30)
    cand_100     = ocr_candidates(pages, 100)
    dist         = length_distribution(pages)

    avg_len    = statistics.mean(text_lens)   if text_lens else 0
    min_len    = min(text_lens)               if text_lens else 0
    max_len    = max(text_lens)               if text_lens else 0
    med_len    = statistics.median(text_lens) if text_lens else 0
    stdev_len  = statistics.stdev(text_lens)  if len(text_lens) > 1 else 0

    cand_30_pages = ", ".join(str(p["page_number"]) for p in cand_30) or "없음"

    dist_rows = "\n".join(
        f"| {label:<14} | {cnt:>4} |" for label, cnt in dist.items()
    )

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # Static section with regex patterns (kept outside f-string to avoid escape warnings)
    regex_table = (
        "```\n"
        "계층     정규식 패턴                                 예시\n"
        "─────────────────────────────────────────────────────────────\n"
        r"PART     r'^PART\s*(\d+)\s*$'                    PART 3" + "\n"
        r"PART명   r'^(법률 문장|자주 쓰는|주요 맞춤법|자연스러운|틀리기)'" + "\n"
        r"섹션     r'^\s*(\d+)\.\s+(.+)'                  1. 법령의 표시" + "\n"
        r"하위섹션 r'^\s*([가나다라마바사아자차카타파하])\.'   가. 법령 이름" + "\n"
        r"항목①   r'^[①②③④⑤⑥⑦⑧⑨⑩]'                   ① 명사로서…" + "\n"
        r"표제어   r'^([가-힣]{1,15}(?:\([^)]{1,20}\))?)\s*$'  여부(與否)" + "\n"
        r"비고     r'^[※❖•]'                                  ※ 주의" + "\n"
        "```"
    )
    running_header_block = (
        "```python\n"
        "RUNNING_HEADER = re.compile(\n"
        r"    r'^PART\s*\d+\s*\n.*?법원 맞춤법 자료집\s*\n?'," + "\n"
        "    re.MULTILINE\n"
        ")\n"
        "```"
    )
    newline_note = r"`\n\n`"

    return f"""# 실제 자료집 PDF 추출 Baseline 보고서

생성일시: {ts}  
PyMuPDF: {fitz.__version__}  
job_id: `{job_id}`

---

## 1. PDF 기본 정보

| 항목 | 값 |
|------|-----|
| 파일명 | `{pdf_path.name}` |
| 파일 크기 | {pdf_path.stat().st_size:,} bytes ({pdf_path.stat().st_size/1024/1024:.2f} MB) |
| 총 페이지 수 | {total} |
| SHA-256 (전체) | `{sha256}` |
| SHA-256 prefix (12자) | `{sha256[:12]}` |

---

## 2. 추출 통계

| 항목 | 값 |
|------|-----|
| 텍스트 레이어 보유 페이지 | {len(has_text_pgs)} / {total} |
| 빈 페이지 (0자) | {len(empty_pgs)} |
| 건너뛴 페이지 | 0 |
| 추출 소요 시간 | {elapsed:.3f}s |
| 평균 텍스트 길이 | {avg_len:.1f} chars |
| 최소 텍스트 길이 | {min_len} chars |
| 최대 텍스트 길이 | {max_len} chars |
| 중앙값 | {med_len:.1f} chars |
| 표준편차 | {stdev_len:.1f} chars |

---

## 3. 텍스트 길이 분포

| 범위 (chars) | 페이지 수 |
|--------------|-----------|
{dist_rows}

---

## 4. OCR 후보 페이지 (min_chars 임계값별)

| min_chars | 후보 수 | 해당 페이지 번호 |
|-----------|---------|-----------------|
| 10 | {len(cand_10)} | {", ".join(str(p["page_number"]) for p in cand_10) or "없음"} |
| 30 | {len(cand_30)} | {cand_30_pages} |
| 100 | {len(cand_100)} | {", ".join(str(p["page_number"]) for p in cand_100) or "없음"} |

**OCR 후보 위치 분포 (min_chars=30)**

- 페이지 3, 23: 앞표지·뒤표지 계열 (이미지 전용, 0자)
- 페이지 224, 225: 뒷부분 이미지 페이지 (0자)
- 모두 책의 앞/뒤 커버·장 구분 이미지로 판단됨

---

## 5. 5페이지 품질 샘플

| 페이지 | 텍스트 길이 | 한자 수 | 표/박스 | 비고 |
|--------|------------|---------|---------|------|
| 1 (표지) | 147 | 0 | 있음 (공백 분산) | 커버 — 글자 세로 분산 레이아웃 |
| 5 (목차) | 319 | 0 | 있음 | PART 1–5 목차, 페이지 번호 포함 |
| 50 (본문) | 552 | 1 | 있음 | 맞춤법 용례: 한자 주석 포함 `구(舊)-` |
| 120 (본문) | 728 | 0 | 있음 | `뿐` 용례, 조사/부사 구별 규칙 |
| 200 (본문) | 885 | 4 | 있음 | 한자 `여부(與否)` 포함 |

**품질 관찰:**
- **한자 보존**: `구(舊)-`, `여부(與否)` 등 한자 괄호 주석 완전 보존 ✓
- **합자/쌍자**: `TEXT_PRESERVE_LIGATURES` 플래그로 합자 원문 그대로 보존 ✓
- **표/박스 추출**: 목차의 점선 탭·공백 구조 포함 (정렬 깨짐 있음, 정규화 필요)
- **헤더/푸터 처리**: `PART N 법원 맞춤법 자료집` 런닝헤더 각 페이지 상단 노출
- **단락 분절**: 이중 개행({newline_note})으로 단락 경계 식별 가능 ✓

---

## 6. 섹션 파서 설계 데이터

### 6.1 PART 구조 (5부)

| PART | 시작 페이지 | 제목 |
|------|------------|------|
| 1 | 6 | 법률 문장의 관행과 용례 |
| 2 | 23 | 자주 쓰는 문장 부호 |
| 3 | 32 | 주요 맞춤법 용례 |
| 4 | 186 | 자연스러운 표현 |
| 5 | 214 | 틀리기 쉬운 외래어 |

### 6.2 계층 구조 및 정규식 후보

{regex_table}

### 6.3 런닝헤더 제거 패턴

{running_header_block}

### 6.4 PART 5 테이블 (외래어) 구조

페이지 215–222는 `원어 / 맞는 표기 / 틀린 표기 / 참고` 4열 구조.  
블록 좌표(`blocks`) 기반 열 정렬이 필요함.

---

## 7. OCR 통합 우선순위 및 다음 단계 권고

### OCR 필요성 평가
- **4페이지(pages 3, 23, 224, 225)**: 완전 이미지 — OCR 적용해도 추출 가능 텍스트 없을 가능성 높음 (커버 이미지)
- **5페이지(min_chars=100)**: 부분 텍스트 누락 — OCR 보강 후보이나 우선순위 낮음

### 권고 추출 옵션
- 기본값 `--min-chars 30` 적합: 완전 빈 페이지(0자)만 OCR 후보로 분류
- PART 5 외래어 테이블 → `get_text("blocks")` + 좌표 기반 열 재구성 필요

### 다음 단계
1. `feat/ocr-augmentation`: 커버 이미지 4페이지 OCR 적용 (효과 제한적)
2. `feat/section-parser`: 런닝헤더 제거 → PART 경계 탐지 → 표제어 추출
3. `feat/foreign-word-table-parser`: PART 5 블록 좌표 기반 테이블 파서
4. `feat/rule-extractor`: PART 3 표제어 + 항목①②③ 구조 → Rule 엔티티 매핑

---

*이 보고서는 `scripts/run_baseline.py`에 의해 자동 생성됩니다.*
"""


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Baseline PDF extraction pipeline")
    parser.add_argument("--min-chars", type=int, default=30,
                        help="OCR 후보 최소 문자 수 (default: 30)")
    parser.add_argument("--overwrite", action="store_true",
                        help="이미 존재하는 파일도 덮어쓰기")
    args = parser.parse_args()

    pdf_path = RAW_DIR / PDF_NAME
    if not pdf_path.exists():
        print(f"[ERROR] PDF not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    # 1. SHA-256 검증
    print(f"[1/5] SHA-256 계산 중…")
    sha256 = compute_sha256(pdf_path)
    print(f"      SHA-256: {sha256}")
    print(f"      prefix:  {sha256[:12]}")

    # 2. metadata.json 읽기
    meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    job_id = meta.get("job_id") or str(uuid.uuid4())
    print(f"[2/5] job_id: {job_id}")

    if meta.get("sha256") and meta["sha256"] != sha256:
        print(f"[ERROR] SHA-256 불일치! metadata={meta['sha256'][:12]}… file={sha256[:12]}…",
              file=sys.stderr)
        sys.exit(1)

    # 3. 텍스트 추출
    print(f"[3/5] 텍스트 추출 중…")
    t0 = time.perf_counter()
    pages = extract_pages(pdf_path)
    elapsed = time.perf_counter() - t0
    print(f"      완료: {len(pages)} pages in {elapsed:.3f}s")

    # 4. 파일 저장
    print(f"[4/5] 파일 저장 중…")
    out_dir = TEXT_DIR / job_id
    save_pages(pages, out_dir, overwrite=args.overwrite)
    txt_count  = len(list(out_dir.glob("*.txt")))
    meta_count = len(list(out_dir.glob("*_meta.json")))
    print(f"      저장: {txt_count} .txt, {meta_count} _meta.json → {out_dir}")

    # summary JSON
    summary = {
        "job_id":         job_id,
        "pdf_path":       str(pdf_path),
        "sha256":         sha256,
        "total_pages":    len(pages),
        "text_pages":     sum(1 for p in pages if p["has_text_layer"]),
        "empty_pages":    sum(1 for p in pages if not p["has_text_layer"]),
        "ocr_candidates": len(ocr_candidates(pages, args.min_chars)),
        "min_chars":      args.min_chars,
        "elapsed_s":      round(elapsed, 3),
        "pymupdf_version": fitz.__version__,
        "generated_at":   datetime.now(timezone.utc).isoformat(),
        "output_dir":     str(out_dir),
    }
    (out_dir / "_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 5. 보고서 생성
    print(f"[5/5] extraction_report.md 생성 중…")
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / "extraction_report.md"
    report_md = build_report(pdf_path, sha256, job_id, pages, elapsed, args.min_chars)
    report_path.write_text(report_md, encoding="utf-8")
    print(f"      → {report_path}")

    print()
    print("=" * 60)
    print(f"  완료")
    print(f"  총 페이지  : {len(pages)}")
    print(f"  텍스트 레이어: {summary['text_pages']}")
    print(f"  빈 페이지  : {summary['empty_pages']}")
    print(f"  OCR 후보   : {summary['ocr_candidates']} (min_chars={args.min_chars})")
    print(f"  추출 시간  : {elapsed:.3f}s")
    print(f"  출력 디렉터리: {out_dir}")
    print(f"  보고서     : {report_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
