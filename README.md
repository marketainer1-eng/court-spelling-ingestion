# Court Spelling Ingestion System
## 법원 맞춤법 자료집 데이터 자산화 시스템

법원도서관 발간 **"법원 맞춤법 자료집 제2전정판"** PDF를  
자동 교정 엔진의 원천 데이터(PostgreSQL 룰 데이터 + RAG 임베딩)로 변환하는  
독립 실행형 데이터 파이프라인 MVP.

---

## 현재 레포 상태 요약

> **초기 빈 레포** (`.git` 만 존재) → 이 커밋으로 MVP 전체 골격 신규 생성

---

## 생성/수정 파일 목록

| 분류 | 파일 |
|---|---|
| 프로젝트 설정 | `pyproject.toml`, `.env.example`, `.gitignore` |
| DB DDL | `db/ddl/001_enums.sql`, `db/ddl/002_tables.sql` |
| SQLAlchemy 모델 | `app/models/rule.py` |
| Alembic | `migrations/env.py`, `migrations/alembic.ini`, `migrations/script.py.mako`, `migrations/versions/0001_initial_schema.py` |
| Pydantic 스키마 | `app/api/schemas/enums.py`, `app/api/schemas/rule.py` |
| FastAPI 앱 | `app/main.py` |
| API 라우터 | `app/api/routes/rule_sets.py`, `app/api/routes/rules.py`, `app/api/routes/rule_chunks.py` |
| Repository | `app/repositories/rule_set_repository.py`, `app/repositories/rule_repository.py`, `app/repositories/rule_chunk_repository.py`, `app/repositories/ingest_job_repository.py` |
| Service | `app/services/ingest_service.py`, `app/services/extraction_service.py`, `app/services/structuring_service.py`, `app/services/rule_service.py`, `app/services/review_service.py`, `app/services/embedding_service.py`, `app/services/quality_service.py` |
| Parser | `app/parsers/pdf_parser.py`, `app/parsers/ocr_parser.py`, `app/parsers/section_parser.py`, `app/parsers/rule_extractor.py` |
| Embedder | `app/embeddings/embedder.py` |
| CLI | `app/cli/main.py`, `app/cli/commands/ingest_cmd.py`, `app/cli/commands/extract_cmd.py`, `app/cli/commands/structure_cmd.py`, `app/cli/commands/rules_cmd.py`, `app/cli/commands/review_cmd.py`, `app/cli/commands/load_cmd.py`, `app/cli/commands/embed_cmd.py`, `app/cli/commands/quality_cmd.py` |
| 테스트 | `tests/conftest.py`, `tests/unit/test_pydantic_schemas.py`, `tests/unit/test_rule_extractor.py`, `tests/unit/test_section_parser.py`, `tests/integration/test_api.py` |
| 데이터 디렉터리 | `data/court_spelling/{raw,text,structured,rules_candidate,rules_reviewed,embeddings,reports}/` |

---

## 파일 트리

```
court-spelling-ingestion/
├── pyproject.toml
├── .env.example
├── .gitignore
├── README.md
│
├── app/
│   ├── main.py                        # FastAPI 앱 진입점
│   ├── core/
│   │   ├── config.py                  # pydantic-settings 설정
│   │   └── logging.py                 # structlog 로깅
│   ├── db/
│   │   ├── base.py                    # SQLAlchemy engine + Base
│   │   └── session.py                 # get_db() FastAPI dependency
│   ├── models/
│   │   └── rule.py                    # SQLAlchemy 2.x ORM 모델 (9개 엔티티)
│   ├── api/
│   │   ├── routes/
│   │   │   ├── rule_sets.py           # GET /rule-sets, /rule-sets/{id}
│   │   │   ├── rules.py               # GET /rules, /rules/{id}, /rules/search
│   │   │   └── rule_chunks.py         # GET /rule-chunks/search
│   │   └── schemas/
│   │       ├── enums.py               # Pydantic ENUM 정의
│   │       └── rule.py                # 모든 Pydantic 모델
│   ├── repositories/
│   │   ├── rule_set_repository.py
│   │   ├── rule_repository.py
│   │   ├── rule_chunk_repository.py
│   │   └── ingest_job_repository.py
│   ├── services/
│   │   ├── ingest_service.py          # PDF 원본 보존
│   │   ├── extraction_service.py      # 텍스트 추출
│   │   ├── structuring_service.py     # 4부 구조 인식
│   │   ├── rule_service.py            # 룰 추출 + DB 적재
│   │   ├── review_service.py          # 감수 시트 생성/반영
│   │   ├── embedding_service.py       # BGE-M3 임베딩
│   │   └── quality_service.py         # 품질 검증
│   ├── parsers/
│   │   ├── pdf_parser.py              # PyMuPDF 텍스트 추출
│   │   ├── ocr_parser.py              # Tesseract OCR 보강
│   │   ├── section_parser.py          # 4부 구조 인식
│   │   └── rule_extractor.py          # deterministic 룰 추출
│   ├── embeddings/
│   │   └── embedder.py
│   └── cli/
│       ├── main.py                    # Typer CLI 진입점
│       └── commands/
│           ├── ingest_cmd.py
│           ├── extract_cmd.py
│           ├── structure_cmd.py
│           ├── rules_cmd.py
│           ├── review_cmd.py
│           ├── load_cmd.py
│           ├── embed_cmd.py
│           └── quality_cmd.py
│
├── db/
│   └── ddl/
│       ├── 001_enums.sql              # PostgreSQL ENUM 타입
│       └── 002_tables.sql             # 9개 테이블 DDL
│
├── migrations/
│   ├── alembic.ini
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py     # 첫 마이그레이션
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_pydantic_schemas.py
│   │   ├── test_rule_extractor.py
│   │   └── test_section_parser.py
│   └── integration/
│       └── test_api.py
│
└── data/
    └── court_spelling/
        ├── raw/          # 원본 PDF 보관 (git 제외)
        ├── text/         # 페이지별 텍스트 추출 결과
        ├── structured/   # 4부 구조 인식 결과
        ├── rules_candidate/   # 룰 후보
        ├── rules_reviewed/    # 감수 완료 룰
        ├── embeddings/   # 임베딩 캐시
        └── reports/      # 품질 보고서
```

---

## 기술 스택

| 항목 | 선택 | 비고 |
|---|---|---|
| Python | 3.12 | |
| Web Framework | FastAPI 0.111+ | 운영 최소 API만 |
| ORM | SQLAlchemy 2.x | |
| Migration | Alembic | |
| DB | PostgreSQL 16 + pgvector | |
| Validation | Pydantic 2.x | |
| CLI | Typer + Rich | |
| PDF 파싱 | PyMuPDF (fitz) | |
| OCR | Tesseract (보강용) | |
| 임베딩 | **BGE-M3** (BAAI/bge-m3, dim=1024) | 한국어·한자 혼용 법률 텍스트 최적화 |
| 로깅 | structlog | |

> **임베딩 모델 변경 금지.** BGE-M3은 한국어·영어·한자 혼용 법률 텍스트에 대해 단일 모델 최고 수준 성능을 보장한다.  
> 변경 필요 시 반드시 벤치마크 결과와 사유를 README에 추가한다.

---

## 핵심 구현 원칙

1. **자료집 원문 충실도 우선** – 임의 의역/요약 금지
2. **모든 룰은 source_page 필수** – 출처 페이지 없는 룰 생성 금지
3. **`auto_apply` 기본값 `false`** – 감수 없이 `auto_apply=true` 설정 금지
4. **`needs_review` 기본값 `true`**
5. **LLM 룰 생성 금지** – 모든 추출은 deterministic 패턴 매칭
6. **reproducible** – 동일 입력 → 동일 출력 보장
7. **실패 명시적 기록** – 조용히 넘기지 않음
8. **여러 룰 분리** – 단일 항목에서 추출된 여러 룰은 합치지 않음
9. **한자 보존** – 한자 의미 보존 필요 항목은 `hanja_preserved=true` 표시, 한글로만 변환 금지
10. **`priority` 기본값 100 고정** – 추출 단계에서 임의 변경 금지

---

## 실행 방법

### 1. 사전 요구사항

```bash
# Python 3.12
python --version   # Python 3.12.x

# PostgreSQL 16 + pgvector
psql --version     # psql (PostgreSQL) 16.x
# pgvector 설치: https://github.com/pgvector/pgvector

# Tesseract (OCR 보강, 선택)
tesseract --version
# sudo apt-get install tesseract-ocr tesseract-ocr-kor  (Ubuntu)
```

### 2. 의존성 설치

```bash
# 가상환경 생성 (권장)
python -m venv .venv
source .venv/bin/activate       # Linux/Mac
# .venv\Scripts\activate        # Windows

# 설치
pip install -e ".[dev]"
```

### 3. 환경 설정

```bash
cp .env.example .env
# .env 파일을 열어 DATABASE_URL 등 설정
# DATABASE_URL=postgresql+psycopg2://court_user:court_pass@localhost:5432/court_spelling
```

### 4. PostgreSQL 데이터베이스 생성

```bash
# PostgreSQL 접속
psql -U postgres

# DB 및 사용자 생성
CREATE USER court_user WITH PASSWORD 'court_pass';
CREATE DATABASE court_spelling OWNER court_user;
GRANT ALL PRIVILEGES ON DATABASE court_spelling TO court_user;
\q

# pgvector 확장 활성화 (superuser 필요)
psql -U postgres -d court_spelling -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

### 5. Alembic 마이그레이션

```bash
# 마이그레이션 실행 (테이블 생성)
alembic -c migrations/alembic.ini upgrade head

# 현재 상태 확인
alembic -c migrations/alembic.ini current

# 새 마이그레이션 생성 (스키마 변경 시)
alembic -c migrations/alembic.ini revision --autogenerate -m "add new column"
```

### 6. FastAPI 서버 실행

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# API 문서 확인
# http://localhost:8000/docs   (Swagger UI)
# http://localhost:8000/redoc  (ReDoc)
# http://localhost:8000/health (헬스체크)
```

### 7. CLI 사용법

```bash
# 전체 도움말
court-spelling --help

# 각 단계 도움말
court-spelling ingest --help
court-spelling extract --help
court-spelling structure --help
court-spelling rules --help
court-spelling review --help
court-spelling load --help
court-spelling embed --help
court-spelling quality --help
```

### 8. 테스트 실행

```bash
# 전체 테스트 (커버리지 포함)
pytest

# 단위 테스트만
pytest tests/unit/

# 통합 테스트만
pytest tests/integration/

# 특정 파일
pytest tests/unit/test_pydantic_schemas.py -v

# 커버리지 리포트
pytest --cov=app --cov-report=html
open htmlcov/index.html
```

---

## 단계별 파이프라인 실행 예시

> **PDF 파일 준비**: `data/court_spelling/raw/` 에 배치

### Step 1: PDF 원본 등록 (`ingest add`)

```bash
court-spelling ingest add ./data/court_spelling/raw/법원-맞춤법-자료집-제2전정판.pdf

# 출력 예시:
# ┌──────────┬──────────────────────────────────────┐
# │ job_id   │ 550e8400-e29b-41d4-a716-446655440000 │
# │ status   │ pending                              │
# │ sha256   │ a1b2c3d4e5f6...                      │
# └──────────┴──────────────────────────────────────┘
# ✓ job_id: 550e8400-e29b-41d4-a716-446655440000

export JOB_ID=550e8400-e29b-41d4-a716-446655440000
```

### Step 2: 텍스트 추출 (`extract text`)

```bash
# PyMuPDF 텍스트 추출 (OCR 없음)
court-spelling extract text $JOB_ID

# OCR 보강 (텍스트가 부족한 페이지에만 적용)
court-spelling extract text $JOB_ID --ocr
court-spelling extract text $JOB_ID --ocr --ocr-min-len 30

# 결과: data/court_spelling/text/<job_id>/page_XXXX.json
```

### Step 3: 4부 구조 인식 (`structure parse`)

```bash
court-spelling structure parse $JOB_ID

# 결과: data/court_spelling/structured/<job_id>/part_01.json ~ part_04.json
# 부별 섹션 수 출력
```

### Step 4: 룰 후보 추출 (`rules extract`)

```bash
court-spelling rules extract $JOB_ID

# 결과: data/court_spelling/rules_candidate/<job_id>/candidates.json
# - auto_apply=false 강제
# - needs_review=true 강제
# - priority=100 고정
# - 출처 페이지 보존
```

### Step 5: Pydantic 검증 (`rules validate`)

```bash
court-spelling rules validate $JOB_ID

# 결과:
# - data/court_spelling/rules_candidate/<job_id>/validated.json  (통과)
# - data/court_spelling/rules_candidate/<job_id>/validation_errors.json  (실패)
```

### Step 6: 감수 시트 생성 (`review build`)

```bash
court-spelling review build $JOB_ID

# 결과: data/court_spelling/rules_reviewed/<job_id>/review_sheet.xlsx
# 감수자가 reviewer_approved 컬럼에 TRUE/FALSE 입력 후 저장
```

### Step 7: 감수 결과 반영 (`review apply`)

```bash
# 감수자 완료 후
court-spelling review apply $JOB_ID

# 커스텀 경로 지정
court-spelling review apply $JOB_ID --sheet-path ./my_review.xlsx

# 결과: data/court_spelling/rules_reviewed/<job_id>/reviewed.json
```

### Step 8: PostgreSQL 적재 (`load db`)

```bash
court-spelling load db $JOB_ID

# idempotent: wrong_pattern + rule_set_id 중복 시 SKIP
# 결과:
# │ created  │ 342  │
# │ skipped  │ 0    │
# │ failed   │ 0    │
```

### Step 9: 임베딩 생성 (`embed build`)

```bash
# 전체 임베딩 (BGE-M3, dim=1024)
court-spelling embed build $JOB_ID

# 청크 크기 조정
court-spelling embed build $JOB_ID --chunk-size 256 --chunk-overlap 32

# 특정 RuleSet만
court-spelling embed build $JOB_ID --rule-set-id <rule_set_id>

# 결과: rule_chunks 테이블에 pgvector 임베딩 저장
```

### Step 10: 품질 검증 (`quality run`)

```bash
court-spelling quality run $JOB_ID

# 검증 항목:
# - source_page 누락 (critical)
# - right_pattern 누락 (critical)
# - auto_apply=true (critical – 반드시 0이어야 함)
# - 빈 description (error)
# - 임베딩 미완료 청크 수

# 결과: data/court_spelling/reports/<job_id>/quality_report_<timestamp>.json
```

### 전체 파이프라인 한 번에 실행 (스크립트)

```bash
#!/bin/bash
set -e

PDF_PATH="./data/court_spelling/raw/법원-맞춤법-자료집-제2전정판.pdf"

# Step 1: ingest
JOB_ID=$(court-spelling ingest add "$PDF_PATH" 2>&1 | grep "job_id:" | awk '{print $NF}')
echo "JOB_ID: $JOB_ID"

# Step 2: extract
court-spelling extract text "$JOB_ID"

# Step 3: structure
court-spelling structure parse "$JOB_ID"

# Step 4: rules extract
court-spelling rules extract "$JOB_ID"

# Step 5: rules validate
court-spelling rules validate "$JOB_ID"

# Step 6: review build (감수자에게 전달)
court-spelling review build "$JOB_ID"

echo "감수 시트 생성 완료. 감수자 완료 후 다음 단계를 실행하세요:"
echo "  court-spelling review apply $JOB_ID"
echo "  court-spelling load db $JOB_ID"
echo "  court-spelling embed build $JOB_ID"
echo "  court-spelling quality run $JOB_ID"
```

---

## DB 엔티티 요약

| 테이블 | 설명 |
|---|---|
| `rule_ingest_jobs` | PDF 등록 이력, SHA-256, 상태 |
| `rule_sets` | 룰 묶음 (4부 구조별) |
| `rules` | 개별 교정 룰 |
| `rule_examples` | 룰 예문 (원문 그대로) |
| `rule_exceptions` | 룰 예외 |
| `rule_synonyms` | 동의어/유사표현 |
| `rule_overrides` | 시스템 전역 override |
| `rule_audit_logs` | 변경 이력 (불변 로그) |
| `rule_chunks` | RAG용 텍스트 청크 + pgvector(1024) |

---

## API 엔드포인트 요약

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 헬스체크 |
| GET | `/rule-sets` | RuleSet 목록 (category, is_active 필터) |
| GET | `/rule-sets/{id}` | RuleSet 단건 |
| GET | `/rules` | 룰 목록 (rule_set_id, category, needs_review, is_active, confidence 필터) |
| GET | `/rules/search` | 키워드 검색 (wrong_pattern, description ILIKE) |
| GET | `/rules/{id}` | 룰 단건 |
| GET | `/rule-chunks/search` | BGE-M3 임베딩 + pgvector HNSW 검색 |

---

## 카테고리 ENUM (자료집 4부 구조)

| 값 | 자료집 부 | 설명 |
|---|---|---|
| `legal_writing_convention` | 1부 | 법률 문장의 관행과 사용례 |
| `punctuation` | 2부 | 문장 부호 |
| `spelling_spacing` | 3부 | 맞춤법과 띄어쓰기 |
| `term_purification` | 4부 | 법률 용어 순화 |

---

## 절대 하지 말아야 할 것

- 자료집 원문 의역/요약 금지
- 출처 페이지 없는 룰 생성 금지
- 감수 없이 `auto_apply=true` 설정 금지
- LLM으로 룰 자동 생성 금지
- 단일 항목 추출 룰 임의 합치기 금지
- 한자 의미 보존 항목을 한글로만 변환 금지
- 추출 단계에서 임의 `priority` 부여 금지 (기본값 100)

---

## PDF 텍스트 추출

### 설계 원칙

| 원칙 | 내용 |
|------|------|
| Deterministic | LLM/추정 금지. PyMuPDF 텍스트 레이어 직독만 사용 |
| 1:1 페이지 보존 | 빈 페이지도 메타데이터로 기록 (파일 생성은 안 함) |
| 원문 충실 | 공백·줄바꿈 포함 원문 그대로 저장, 전처리 없음 |
| 실패 명시 | 오류 발생 페이지는 `skipped` + `error` 필드에 메시지 기록 |
| SHA-256 검증 | 추출 전 파일 해시와 DB 기록 해시 일치 여부 확인 |
| 재현 가능 | 동일 입력 → 동일 출력 보장 |

### 출력 파일 구조

```
data/court_spelling/text/<job_id>/
├── page_0001.txt          # 텍스트 레이어 있는 페이지 (원문 그대로)
├── page_0001_meta.json    # 페이지 메타데이터 (모든 페이지)
├── page_0002_meta.json    # 빈 페이지: .txt 없음, _meta.json만 생성
│   ...
├── _summary.json          # 전체 추출 요약
data/court_spelling/reports/
└── extraction_report.md   # 마크다운 리포트 (자동 생성)
```

### 페이지 메타데이터 스키마 (`page_NNNN_meta.json`)

```json
{
  "page_index": 0,
  "page_number": 1,
  "text_length": 342,
  "char_count": 342,
  "has_text_layer": true,
  "extraction_method": "text_layer",
  "block_count": 5,
  "error": null
}
```

`extraction_method` 값:
- `"text_layer"` — 텍스트 블록 1개 이상 추출 성공
- `"empty"` — 텍스트 블록 없음 (이미지 스캔 페이지 등)
- `"skipped"` — 페이지 추출 중 오류 발생

### CLI 사용법

```bash
# DB IngestJob 기준 실행 (sha256 검증 포함)
court-spelling extract text --job-id $JOB_ID

# PDF 직접 지정 (DB 없이)
court-spelling extract text --input data/court_spelling/raw/book.pdf

# OCR 보강 후보 임계치 조정 (텍스트 < 50자 페이지를 OCR 후보로 표시)
court-spelling extract text --job-id $JOB_ID --min-chars 50

# 기존 결과 덮어쓰기
court-spelling extract text --job-id $JOB_ID --overwrite

# 출력 디렉터리 지정
court-spelling extract text --input book.pdf --output /tmp/extracted
```

### OCR 보강 후보

`extraction_report.md` 에 `min_chars` 임계치 미만 페이지 목록이 자동으로 기록된다.  
OCR 실제 보강은 다음 단계(`--ocr` 옵션)에서 진행한다.

### 의존 라이브러리

| 라이브러리 | 용도 | 버전 |
|-----------|------|------|
| PyMuPDF (fitz) | PDF 텍스트 레이어 추출 | ≥ 1.24.0 |

### 테스트

```bash
# 단위 테스트 (PDFParser, 46개)
pytest tests/unit/test_pdf_parser.py -v

# 통합 테스트 (ExtractionService E2E, 37개)
pytest tests/integration/test_extraction_pipeline.py -v

# 샘플 PDF 재생성 (fixtures 초기화 시)
python tests/fixtures/sample_pdfs/generate_samples.py
```

---

## MVP 완료 기준 체크리스트

- [x] 레포 부트스트랩 완료
- [x] DDL / SQLAlchemy 2.x / Alembic 초기 설정
- [x] Pydantic 2.x 모델 검증 (rule_type=replace→right_pattern 필수, priority 범위, auto_apply 강제 등)
- [x] Typer CLI: ingest → extract → structure → rules → review → load → embed → quality
- [x] FastAPI 최소 API 엔드포인트 (GET 6개)
- [x] README 실행 방법 명시
- [x] pytest 단위/통합 테스트 구조
- [x] **PDF 텍스트 추출 실제 구현** (PyMuPDF, 194 tests passing)

---

## 원본 PDF 정보

| 항목 | 값 |
|---|---|
| 제목 | 법원 맞춤법 자료집 |
| 판 | 제2전정판 |
| 발간 주체 | 법원도서관 |
| 발간등록번호 | 32-9740124-001647-01 |
| 배치 경로 | `data/court_spelling/raw/` |
| 라이선스 | `license_review_required: true` |
