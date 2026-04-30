-- db/ddl/001_enums.sql
-- 법원 맞춤법 자료집 4부 구조에 대응하는 ENUM 타입 정의

BEGIN;

-- 자료집 4부 구조 카테고리
CREATE TYPE rule_category AS ENUM (
    'legal_writing_convention',  -- 1부: 법률 문장의 관행과 사용례
    'punctuation',               -- 2부: 문장 부호
    'spelling_spacing',          -- 3부: 맞춤법과 띄어쓰기
    'term_purification'          -- 4부: 법률 용어 순화
);

-- 룰 적용 범위
CREATE TYPE rule_scope AS ENUM (
    'global',     -- 전체 적용
    'document',   -- 문서 단위
    'section'     -- 섹션 단위
);

-- 룰 패턴 종류
CREATE TYPE rule_pattern_kind AS ENUM (
    'exact',    -- 완전 일치
    'prefix',   -- 접두 일치
    'suffix',   -- 접미 일치
    'regex',    -- 정규표현식
    'contains'  -- 포함
);

-- 룰 액션 타입
CREATE TYPE rule_action_type AS ENUM (
    'replace',  -- 대체
    'flag',     -- 표시만
    'suggest'   -- 제안
);

-- 룰 신뢰도
CREATE TYPE rule_confidence AS ENUM (
    'high',    -- 명확한 규칙 (예/아니오 판단 가능)
    'medium',  -- 문맥 의존 가능성 있음
    'low'      -- 감수 필수
);

-- 예문 종류
CREATE TYPE rule_example_kind AS ENUM (
    'wrong',    -- 틀린 예
    'correct',  -- 맞는 예
    'context'   -- 문맥 예시
);

-- override 액션
CREATE TYPE rule_override_action AS ENUM (
    'disable',   -- 해당 룰 비활성화
    'replace',   -- 다른 패턴으로 대체
    'adjust_priority'  -- 우선순위 조정
);

-- 감사 변경 종류
CREATE TYPE rule_audit_change_kind AS ENUM (
    'created',
    'updated',
    'deleted',
    'approved',
    'rejected',
    'override_applied',
    'override_removed'
);

-- ingest job 상태
CREATE TYPE ingest_job_status AS ENUM (
    'pending',
    'running',
    'completed',
    'failed',
    'partial'
);

COMMIT;
