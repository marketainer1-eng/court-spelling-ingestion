#!/usr/bin/env bash
# scripts/init_db.sh
# ─────────────────────────────────────────────────────────────────────────────
# 로컬 PostgreSQL 초기화 스크립트
#   - DB / 유저 생성 (멱등)
#   - uuid-ossp, vector 확장 활성화
#   - DDL 파일 적용 (선택)
#   - Alembic 마이그레이션 실행 (선택)
#
# 사용법:
#   chmod +x scripts/init_db.sh
#   ./scripts/init_db.sh                  # 기본 설정
#   DB_NAME=mydb DB_USER=myuser ./scripts/init_db.sh
#   ./scripts/init_db.sh --with-alembic   # Alembic 마이그레이션까지 실행
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

# ── 환경 변수 (기본값) ────────────────────────────────────────────────────────
DB_NAME="${DB_NAME:-court_spelling}"
DB_USER="${DB_USER:-court_user}"
DB_PASS="${DB_PASS:-court_pass}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
PGPASSWORD="${PGPASSWORD:-}"         # postgres 슈퍼유저 비밀번호
RUN_ALEMBIC=false

# ── 인수 파싱 ─────────────────────────────────────────────────────────────────
for arg in "$@"; do
  case $arg in
    --with-alembic) RUN_ALEMBIC=true ;;
    *) echo "알 수 없는 옵션: $arg"; exit 1 ;;
  esac
done

# ── 색상 출력 헬퍼 ────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
info()    { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*" >&2; }
success() { echo -e "${GREEN}[OK]${NC}    $*"; }

# ── psql 래퍼 (슈퍼유저) ──────────────────────────────────────────────────────
pg_exec() {
  local db="${1:-postgres}"
  shift
  PGPASSWORD="$PGPASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U postgres -d "$db" -v ON_ERROR_STOP=1 "$@"
}

# ── 사전 확인 ─────────────────────────────────────────────────────────────────
command -v psql >/dev/null 2>&1 || { error "psql 이 PATH 에 없습니다. PostgreSQL 클라이언트를 설치하세요."; exit 1; }

echo ""
echo "═══════════════════════════════════════════════════════════════"
echo "  Court Spelling Ingestion — PostgreSQL 초기화"
echo "  Host : ${DB_HOST}:${DB_PORT}"
echo "  DB   : ${DB_NAME}"
echo "  User : ${DB_USER}"
echo "═══════════════════════════════════════════════════════════════"
echo ""

# ── 1. 유저 생성 (멱등) ───────────────────────────────────────────────────────
info "1/5 · 데이터베이스 유저 확인 / 생성 → ${DB_USER}"
pg_exec postgres <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (
    SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_USER}'
  ) THEN
    CREATE USER "${DB_USER}" WITH PASSWORD '${DB_PASS}';
    RAISE NOTICE 'User ${DB_USER} created.';
  ELSE
    RAISE NOTICE 'User ${DB_USER} already exists — skip.';
  END IF;
END
\$\$;
SQL
success "유저 준비 완료"

# ── 2. DB 생성 (멱등) ─────────────────────────────────────────────────────────
info "2/5 · 데이터베이스 확인 / 생성 → ${DB_NAME}"
DB_EXISTS=$(pg_exec postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'")
if [[ "$DB_EXISTS" != "1" ]]; then
  pg_exec postgres -c "CREATE DATABASE \"${DB_NAME}\" OWNER \"${DB_USER}\";"
  success "DB 생성 완료"
else
  warn "DB ${DB_NAME} 이미 존재 — 건너뜀"
fi

# ── 3. 권한 부여 ──────────────────────────────────────────────────────────────
info "3/5 · 권한 부여"
pg_exec postgres -c "GRANT ALL PRIVILEGES ON DATABASE \"${DB_NAME}\" TO \"${DB_USER}\";"
success "권한 설정 완료"

# ── 4. 확장 활성화 ────────────────────────────────────────────────────────────
info "4/5 · uuid-ossp, vector 확장 활성화"
pg_exec "$DB_NAME" <<SQL
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS vector;
SQL
success "확장 활성화 완료"

# ── 5. Alembic 마이그레이션 (선택) ───────────────────────────────────────────
if [[ "$RUN_ALEMBIC" == "true" ]]; then
  info "5/5 · Alembic 마이그레이션 실행"
  command -v alembic >/dev/null 2>&1 || { error "alembic 이 PATH 에 없습니다. (pip install -e '.[dev]')"; exit 1; }
  export DATABASE_URL="postgresql+psycopg2://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}"
  alembic upgrade head
  success "마이그레이션 완료"
else
  info "5/5 · Alembic 건너뜀 (--with-alembic 옵션으로 실행 가능)"
fi

echo ""
echo "═══════════════════════════════════════════════════════════════"
success "PostgreSQL 초기화 완료!"
echo ""
echo "  .env 에 아래 값을 설정하세요:"
echo "  DATABASE_URL=postgresql+psycopg2://${DB_USER}:${DB_PASS}@${DB_HOST}:${DB_PORT}/${DB_NAME}"
echo ""
echo "  Alembic 마이그레이션:"
echo "  alembic upgrade head"
echo "═══════════════════════════════════════════════════════════════"
echo ""
