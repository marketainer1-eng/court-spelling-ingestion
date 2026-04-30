-- docker/postgres/initdb/01_init.sql
-- PostgreSQL 컨테이너 최초 기동 시 자동 실행되는 초기화 스크립트
-- POSTGRES_DB=court_spelling 으로 이미 생성된 DB 에 확장과 유저를 추가한다.

-- ── 확장 활성화 ────────────────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector;

-- ── 애플리케이션 유저 생성 (멱등) ─────────────────────────────────────────
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT FROM pg_catalog.pg_roles WHERE rolname = 'court_user'
  ) THEN
    CREATE USER court_user WITH PASSWORD 'court_pass';
    RAISE NOTICE 'User court_user created.';
  END IF;
END
$$;

GRANT ALL PRIVILEGES ON DATABASE court_spelling TO court_user;
GRANT ALL ON SCHEMA public TO court_user;
