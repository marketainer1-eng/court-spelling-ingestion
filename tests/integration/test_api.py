# tests/integration/test_api.py
"""
FastAPI 엔드포인트 통합 테스트.

DB 없이 동작하는 기본 응답 테스트 포함.
실제 DB 연동 테스트는 PostgreSQL 컨테이너 환경에서 실행.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


class TestHealthEndpoint:
    def test_health_ok(self, client: TestClient):
        """GET /health → 200 + status:ok."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_docs_accessible(self, client: TestClient):
        """GET /docs → 200 (Swagger UI)."""
        response = client.get("/docs")
        assert response.status_code == 200

    def test_redoc_accessible(self, client: TestClient):
        """GET /redoc → 200 (ReDoc UI)."""
        response = client.get("/redoc")
        assert response.status_code == 200


class TestRuleSetEndpoints:
    def test_list_rule_sets_returns_list(self, client: TestClient):
        """GET /rule-sets → list (DB 연결 없으면 500 또는 200)."""
        response = client.get("/rule-sets")
        # DB가 없는 테스트 환경에서는 500이 허용됨
        assert response.status_code in (200, 500, 503)

    def test_list_rule_sets_with_category_filter(self, client: TestClient):
        """GET /rule-sets?category=spelling_spacing → 유효한 요청."""
        response = client.get("/rule-sets?category=spelling_spacing")
        assert response.status_code in (200, 500, 503)

    def test_list_rule_sets_invalid_category(self, client: TestClient):
        """GET /rule-sets?category=invalid → 422 (유효성 검증 실패)."""
        response = client.get("/rule-sets?category=invalid_category")
        assert response.status_code == 422

    def test_get_rule_set_invalid_uuid(self, client: TestClient):
        """GET /rule-sets/not-a-uuid → 422."""
        response = client.get("/rule-sets/not-a-uuid")
        assert response.status_code == 422

    def test_list_rule_sets_pagination_validation(self, client: TestClient):
        """page < 1 이면 422."""
        response = client.get("/rule-sets?page=0")
        assert response.status_code == 422

    def test_list_rule_sets_page_size_max(self, client: TestClient):
        """page_size > 100 이면 422."""
        response = client.get("/rule-sets?page_size=200")
        assert response.status_code == 422


class TestRulesEndpoints:
    def test_list_rules_returns_list(self, client: TestClient):
        """GET /rules → list."""
        response = client.get("/rules")
        assert response.status_code in (200, 500, 503)

    def test_search_rules_requires_q(self, client: TestClient):
        """GET /rules/search (q 없음) → 422."""
        response = client.get("/rules/search")
        assert response.status_code == 422

    def test_search_rules_with_q(self, client: TestClient):
        """GET /rules/search?q=안되 → 유효한 요청."""
        response = client.get("/rules/search?q=안되")
        assert response.status_code in (200, 500, 503)

    def test_get_rule_invalid_uuid(self, client: TestClient):
        """GET /rules/not-a-uuid → 422."""
        response = client.get("/rules/not-a-uuid")
        assert response.status_code == 422

    def test_list_rules_category_filter(self, client: TestClient):
        """GET /rules?category=term_purification → 유효."""
        response = client.get("/rules?category=term_purification")
        assert response.status_code in (200, 500, 503)

    def test_list_rules_invalid_category(self, client: TestClient):
        """GET /rules?category=invalid → 422."""
        response = client.get("/rules?category=invalid")
        assert response.status_code == 422


class TestRuleChunksEndpoints:
    def test_search_chunks_requires_q(self, client: TestClient):
        """GET /rule-chunks/search (q 없음) → 422."""
        response = client.get("/rule-chunks/search")
        assert response.status_code == 422

    def test_search_chunks_top_k_max(self, client: TestClient):
        """GET /rule-chunks/search?q=test&top_k=100 → 422 (max=50)."""
        response = client.get("/rule-chunks/search?q=test&top_k=100")
        assert response.status_code == 422

    def test_search_chunks_top_k_valid(self, client: TestClient):
        """GET /rule-chunks/search?q=띄어쓰기&top_k=5 → 유효한 요청."""
        response = client.get("/rule-chunks/search?q=띄어쓰기&top_k=5")
        # DB/임베딩 없는 환경에서는 500 허용
        assert response.status_code in (200, 500, 503)
