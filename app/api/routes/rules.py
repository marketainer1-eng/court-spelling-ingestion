# app/api/routes/rules.py
"""
GET /rules
GET /rules/{rule_id}
GET /rules/search

request schema  : query params
response schema : RuleOut / list[RuleOut]
처리 흐름       : router → RuleRepository → rules 테이블
사용 테이블     : rules, rule_examples, rule_exceptions, rule_synonyms
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.schemas.enums import RuleCategory, RuleConfidence
from app.api.schemas.rule import RuleOut
from app.db.session import get_db
from app.repositories.rule_repository import RuleRepository

router = APIRouter()


@router.get("/search", response_model=list[RuleOut], summary="룰 키워드 검색")
def search_rules(
    q: str = Query(..., min_length=1, description="검색어 (wrong_pattern, description 대상)"),
    category: RuleCategory | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[RuleOut]:
    """
    wrong_pattern 또는 description에 q가 포함된 룰을 반환한다.

    request:
      - q: str (필수) – 검색어
      - category: RuleCategory (선택)
      - page, page_size

    처리 흐름:
      1. RuleRepository.search(q, category, offset, limit)
      2. ILIKE 검색 (rules.wrong_pattern ILIKE %q% OR rules.description ILIKE %q%)
      3. RuleOut 변환 후 반환

    사용 테이블: rules (+ eager load: rule_examples, rule_exceptions, rule_synonyms)
    """
    repo = RuleRepository(db)
    offset = (page - 1) * page_size
    items = repo.search(q=q, category=category, offset=offset, limit=page_size)
    return [RuleOut.model_validate(item) for item in items]


@router.get("", response_model=list[RuleOut], summary="룰 목록 조회")
def list_rules(
    rule_set_id: uuid.UUID | None = Query(None),
    category: RuleCategory | None = Query(None),
    needs_review: bool | None = Query(None),
    is_active: bool | None = Query(None),
    confidence: RuleConfidence | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[RuleOut]:
    """
    룰 목록을 반환한다.

    request:
      - rule_set_id: UUID (선택)
      - category: RuleCategory (선택)
      - needs_review: bool (선택)
      - is_active: bool (선택)
      - confidence: RuleConfidence (선택)
      - page, page_size

    처리 흐름:
      1. RuleRepository.list(filters, offset, limit)
      2. RuleOut 변환 후 반환

    사용 테이블: rules (+ eager load: rule_examples, rule_exceptions, rule_synonyms)
    """
    repo = RuleRepository(db)
    offset = (page - 1) * page_size
    items = repo.list(
        rule_set_id=rule_set_id,
        category=category,
        needs_review=needs_review,
        is_active=is_active,
        confidence=confidence,
        offset=offset,
        limit=page_size,
    )
    return [RuleOut.model_validate(item) for item in items]


@router.get("/{rule_id}", response_model=RuleOut, summary="룰 단건 조회")
def get_rule(
    rule_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RuleOut:
    """
    rule_id 에 해당하는 룰을 반환한다.
    존재하지 않으면 404를 반환한다.

    사용 테이블: rules, rule_examples, rule_exceptions, rule_synonyms
    """
    repo = RuleRepository(db)
    item = repo.get_by_id(rule_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Rule({rule_id}) not found")
    return RuleOut.model_validate(item)
