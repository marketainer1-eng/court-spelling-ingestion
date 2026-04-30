# tests/integration/test_api_endpoints.py
"""
FastAPI endpoint 통합 테스트.
TestClient + SQLite (파일 기반) DB 로 응답 형식을 검증한다.

SQLite 주의 사항:
  - pgvector Vector 컬럼 → Text 로 패치
  - PostgreSQL JSONB → SQLite JSON 으로 패치
  - SQLite :memory: 는 연결마다 새 DB → 파일 기반 DB 사용
"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import JSON, Text, create_engine
from sqlalchemy.orm import sessionmaker

# 모델 등록 (Base.metadata 채우기) → create_all 전에 반드시 import
import app.models.rule  # noqa: F401
from app.db.base import Base
from app.db.session import get_db
from app.main import app as fastapi_app


# ── SQLite 파일 기반 엔진 (in-memory는 연결마다 초기화됨) ──────
_db_fd, _db_path = tempfile.mkstemp(suffix=".sqlite3")
os.close(_db_fd)
_SQLITE_URL = f"sqlite:///{_db_path}?check_same_thread=False"

_test_engine = create_engine(_SQLITE_URL, echo=False)

# pgvector / JSONB 타입을 SQLite 호환 타입으로 교체 (create_all 전에 수행)
for _table in Base.metadata.tables.values():
    for _col in _table.columns:
        _type_name = _col.type.__class__.__name__
        if _type_name == "Vector":
            _col.type = Text()
        elif _type_name == "JSONB":
            _col.type = JSON()

# 같은 엔진으로 테이블 생성
Base.metadata.create_all(bind=_test_engine)

_TestSessionLocal = sessionmaker(
    bind=_test_engine, autocommit=False, autoflush=False
)


def _override_get_db():
    """FastAPI dependency 교체 – SQLite 파일 기반 세션 반환."""
    db = _TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


# dependency 교체 (모듈 로드 시점에 등록)
fastapi_app.dependency_overrides[get_db] = _override_get_db

client = TestClient(fastapi_app, raise_server_exceptions=False)


def teardown_module(module):
    """테스트 종료 후 임시 DB 파일 삭제."""
    _test_engine.dispose()
    try:
        os.unlink(_db_path)
    except OSError:
        pass


# ── 테스트 ─────────────────────────────────────────────────────

class TestHealthEndpoint:
    def test_health_returns_ok(self):
        """GET /health → 200 + {"status": "ok"}"""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data


class TestRuleSetEndpoints:
    def test_list_rule_sets_returns_empty_list(self):
        """GET /rule-sets → 200 + 빈 리스트 (초기 상태)"""
        response = client.get("/rule-sets")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_list_rule_sets_with_category_filter(self):
        """GET /rule-sets?category=spelling_spacing → 200"""
        response = client.get("/rule-sets?category=spelling_spacing")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_list_rule_sets_with_all_categories(self):
        """각 카테고리 필터로 200 응답."""
        for cat in [
            "legal_writing_convention",
            "punctuation",
            "spelling_spacing",
            "term_purification",
        ]:
            response = client.get(f"/rule-sets?category={cat}")
            assert response.status_code == 200, f"category={cat} → {response.status_code}"

    def test_get_nonexistent_rule_set_returns_404(self):
        """GET /rule-sets/{nonexistent_id} → 404"""
        fake_id = "00000000-0000-0000-0000-000000000001"
        response = client.get(f"/rule-sets/{fake_id}")
        assert response.status_code == 404

    def test_invalid_uuid_returns_422(self):
        """GET /rule-sets/not-a-uuid → 422"""
        response = client.get("/rule-sets/not-a-uuid")
        assert response.status_code == 422

    def test_list_rule_sets_invalid_category(self):
        """GET /rule-sets?category=invalid → 422"""
        response = client.get("/rule-sets?category=invalid_category")
        assert response.status_code == 422

    def test_list_rule_sets_pagination_validation(self):
        """page < 1 이면 422."""
        response = client.get("/rule-sets?page=0")
        assert response.status_code == 422

    def test_list_rule_sets_page_size_max(self):
        """page_size > 100 이면 422."""
        response = client.get("/rule-sets?page_size=200")
        assert response.status_code == 422

    def test_list_rule_sets_is_active_filter(self):
        """GET /rule-sets?is_active=true → 200"""
        response = client.get("/rule-sets?is_active=true")
        assert response.status_code == 200

    def test_list_rule_sets_pagination(self):
        """GET /rule-sets?page=1&page_size=5 → 200"""
        response = client.get("/rule-sets?page=1&page_size=5")
        assert response.status_code == 200


class TestRulesEndpoints:
    def test_list_rules_returns_empty_list(self):
        """GET /rules → 200 + 빈 리스트 (초기 상태)"""
        response = client.get("/rules")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_list_rules_with_filters(self):
        """GET /rules?category=spelling_spacing&needs_review=true → 200"""
        response = client.get(
            "/rules?category=spelling_spacing&needs_review=true"
        )
        assert response.status_code == 200

    def test_list_rules_is_active_filter(self):
        """GET /rules?is_active=false → 200"""
        response = client.get("/rules?is_active=false")
        assert response.status_code == 200

    def test_search_rules_requires_q(self):
        """GET /rules/search (q 파라미터 없음) → 422"""
        response = client.get("/rules/search")
        assert response.status_code == 422

    def test_search_rules_with_q_returns_list(self):
        """GET /rules/search?q=당해 → 200 + list"""
        response = client.get("/rules/search?q=당해")
        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_search_rules_with_category(self):
        """GET /rules/search?q=기재&category=term_purification → 200"""
        response = client.get(
            "/rules/search?q=기재&category=term_purification"
        )
        assert response.status_code == 200

    def test_get_nonexistent_rule_returns_404(self):
        """GET /rules/{nonexistent_id} → 404"""
        fake_id = "00000000-0000-0000-0000-000000000002"
        response = client.get(f"/rules/{fake_id}")
        assert response.status_code == 404

    def test_rules_pagination_params(self):
        """GET /rules?page=1&page_size=10 → 200"""
        response = client.get("/rules?page=1&page_size=10")
        assert response.status_code == 200

    def test_rules_page_size_limit(self):
        """GET /rules?page_size=200 (한계 초과) → 422"""
        response = client.get("/rules?page_size=200")
        assert response.status_code == 422

    def test_get_rule_invalid_uuid(self):
        """GET /rules/not-a-uuid → 422"""
        response = client.get("/rules/not-a-uuid")
        assert response.status_code == 422

    def test_list_rules_invalid_category(self):
        """GET /rules?category=invalid → 422"""
        response = client.get("/rules?category=invalid")
        assert response.status_code == 422

    def test_list_rules_confidence_filter(self):
        """GET /rules?confidence=high → 200"""
        response = client.get("/rules?confidence=high")
        assert response.status_code == 200


class TestRuleChunksEndpoints:
    def test_search_chunks_requires_q(self):
        """GET /rule-chunks/search (q 없음) → 422"""
        response = client.get("/rule-chunks/search")
        assert response.status_code == 422

    def test_search_chunks_top_k_max(self):
        """GET /rule-chunks/search?q=test&top_k=100 → 422 (max=50)"""
        response = client.get("/rule-chunks/search?q=test&top_k=100")
        assert response.status_code == 422

    def test_search_chunks_top_k_zero(self):
        """GET /rule-chunks/search?q=test&top_k=0 → 422"""
        response = client.get("/rule-chunks/search?q=test&top_k=0")
        assert response.status_code == 422
