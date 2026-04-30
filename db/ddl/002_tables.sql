-- db/ddl/002_tables.sql
-- 법원 맞춤법 자료집 데이터 자산화 시스템 핵심 테이블 DDL

BEGIN;

-- ────────────────────────────────────────────────────────────
-- pgvector 확장 활성화
-- ────────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector;

-- ────────────────────────────────────────────────────────────
-- rule_ingest_jobs
-- PDF 원본 등록 및 파이프라인 실행 이력
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_ingest_jobs (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    source_path     TEXT        NOT NULL,
    sha256          CHAR(64)    NOT NULL,
    title           TEXT        NOT NULL,
    edition         TEXT        NOT NULL,
    publisher       TEXT        NOT NULL,
    registration_number TEXT    NOT NULL,
    license_review_required BOOLEAN NOT NULL DEFAULT true,
    status          ingest_job_status NOT NULL DEFAULT 'pending',
    total_pages     INTEGER,
    processed_pages INTEGER     DEFAULT 0,
    error_message   TEXT,
    metadata_json   JSONB       NOT NULL DEFAULT '{}',
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX uq_ingest_jobs_sha256 ON rule_ingest_jobs (sha256);
CREATE INDEX idx_ingest_jobs_status ON rule_ingest_jobs (status);

-- ────────────────────────────────────────────────────────────
-- rule_sets
-- 룰 묶음 (자료집 단위 또는 4부 단위)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_sets (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    ingest_job_id   UUID        NOT NULL REFERENCES rule_ingest_jobs(id) ON DELETE RESTRICT,
    name            TEXT        NOT NULL,
    description     TEXT,
    category        rule_category NOT NULL,
    version         TEXT        NOT NULL DEFAULT '1.0.0',
    is_active       BOOLEAN     NOT NULL DEFAULT false,
    source_part     SMALLINT    NOT NULL CHECK (source_part BETWEEN 1 AND 4),
    source_section  TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_sets_category ON rule_sets (category);
CREATE INDEX idx_rule_sets_ingest_job ON rule_sets (ingest_job_id);
CREATE INDEX idx_rule_sets_active ON rule_sets (is_active);

-- ────────────────────────────────────────────────────────────
-- rules
-- 개별 교정 룰
-- ────────────────────────────────────────────────────────────
CREATE TABLE rules (
    id                  UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_set_id         UUID        NOT NULL REFERENCES rule_sets(id) ON DELETE RESTRICT,
    rule_type           rule_action_type NOT NULL,
    scope               rule_scope  NOT NULL DEFAULT 'global',
    category            rule_category NOT NULL,
    pattern_kind        rule_pattern_kind NOT NULL DEFAULT 'exact',
    wrong_pattern       TEXT        NOT NULL,
    right_pattern       TEXT,           -- rule_type=replace 일 때 필수
    description         TEXT        NOT NULL,
    rationale           TEXT,           -- 원문 근거 (원문 그대로)
    source_page         INTEGER     NOT NULL CHECK (source_page > 0),
    source_section      TEXT,
    source_item_id      TEXT,           -- 자료집 내 항목 식별자
    priority            INTEGER     NOT NULL DEFAULT 100 CHECK (priority BETWEEN 0 AND 10000),
    confidence          rule_confidence NOT NULL DEFAULT 'medium',
    auto_apply          BOOLEAN     NOT NULL DEFAULT false,  -- 기본값 false 강제
    needs_review        BOOLEAN     NOT NULL DEFAULT true,   -- 기본값 true 강제
    is_active           BOOLEAN     NOT NULL DEFAULT false,
    hanja_preserved     BOOLEAN     NOT NULL DEFAULT false,  -- 한자 보존 여부 표시
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- rule_type=replace 이면 right_pattern이 반드시 존재해야 함
    CONSTRAINT chk_replace_needs_right_pattern
        CHECK (rule_type != 'replace' OR right_pattern IS NOT NULL)
);

CREATE INDEX idx_rules_rule_set ON rules (rule_set_id);
CREATE INDEX idx_rules_category ON rules (category);
CREATE INDEX idx_rules_wrong_pattern ON rules (wrong_pattern);
CREATE INDEX idx_rules_active ON rules (is_active);
CREATE INDEX idx_rules_needs_review ON rules (needs_review);
CREATE INDEX idx_rules_source_page ON rules (source_page);

-- ────────────────────────────────────────────────────────────
-- rule_examples
-- 룰의 예문 (원문 그대로 보존)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_examples (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    kind            rule_example_kind NOT NULL,
    text            TEXT        NOT NULL,  -- 원문 그대로 보존
    source_page     INTEGER     NOT NULL CHECK (source_page > 0),
    display_order   SMALLINT    NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_examples_rule ON rule_examples (rule_id);
CREATE INDEX idx_rule_examples_kind ON rule_examples (kind);

-- ────────────────────────────────────────────────────────────
-- rule_exceptions
-- 룰 예외 (예: 특정 문맥에서는 적용 안 함)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_exceptions (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    exception_pattern TEXT      NOT NULL,
    description     TEXT        NOT NULL,
    source_page     INTEGER     NOT NULL CHECK (source_page > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_exceptions_rule ON rule_exceptions (rule_id);

-- ────────────────────────────────────────────────────────────
-- rule_synonyms
-- 동의어/유사표현 목록
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_synonyms (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    synonym         TEXT        NOT NULL,
    source_page     INTEGER     NOT NULL CHECK (source_page > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_synonyms_rule ON rule_synonyms (rule_id);
CREATE UNIQUE INDEX uq_rule_synonyms ON rule_synonyms (rule_id, synonym);

-- ────────────────────────────────────────────────────────────
-- rule_overrides
-- 개별 룰 override (현재는 시스템 전역만 지원; 로펌/사건 단위는 MVP 제외)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_overrides (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        NOT NULL REFERENCES rules(id) ON DELETE CASCADE,
    override_action rule_override_action NOT NULL,
    override_value  TEXT,           -- replace 시 대체 패턴, adjust_priority 시 새 우선순위
    reason          TEXT        NOT NULL,
    created_by      TEXT        NOT NULL DEFAULT 'system',
    is_active       BOOLEAN     NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_overrides_rule ON rule_overrides (rule_id);
CREATE INDEX idx_rule_overrides_active ON rule_overrides (is_active);

-- ────────────────────────────────────────────────────────────
-- rule_audit_logs
-- 모든 룰 변경 이력 (불변 로그)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_audit_logs (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        NOT NULL,  -- 삭제된 룰도 이력 보존 (FK 제거)
    change_kind     rule_audit_change_kind NOT NULL,
    before_json     JSONB,
    after_json      JSONB,
    changed_by      TEXT        NOT NULL DEFAULT 'system',
    change_reason   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_rule ON rule_audit_logs (rule_id);
CREATE INDEX idx_audit_logs_created ON rule_audit_logs (created_at DESC);
CREATE INDEX idx_audit_logs_change_kind ON rule_audit_logs (change_kind);

-- ────────────────────────────────────────────────────────────
-- rule_chunks
-- RAG용 텍스트 청크 + pgvector 임베딩
-- 임베딩 모델: BGE-M3 (dim=1024)
-- ────────────────────────────────────────────────────────────
CREATE TABLE rule_chunks (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    rule_id         UUID        REFERENCES rules(id) ON DELETE CASCADE,
    rule_set_id     UUID        REFERENCES rule_sets(id) ON DELETE CASCADE,
    chunk_text      TEXT        NOT NULL,
    chunk_index     SMALLINT    NOT NULL DEFAULT 0,
    source_page     INTEGER     NOT NULL CHECK (source_page > 0),
    embedding       vector(1024),   -- BGE-M3 출력 차원 1024
    embedding_model TEXT        NOT NULL DEFAULT 'BAAI/bge-m3',
    embedding_at    TIMESTAMPTZ,
    metadata_json   JSONB       NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rule_chunks_rule ON rule_chunks (rule_id);
CREATE INDEX idx_rule_chunks_rule_set ON rule_chunks (rule_set_id);
CREATE INDEX idx_rule_chunks_source_page ON rule_chunks (source_page);

-- pgvector HNSW 인덱스 (코사인 유사도 검색용)
CREATE INDEX idx_rule_chunks_embedding
    ON rule_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

COMMIT;
