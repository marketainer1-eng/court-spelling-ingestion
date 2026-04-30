# app/api/routes/rule_sets.py
"""
GET /rule-sets
GET /rule-sets/{rule_set_id}

request schema  : query params (page, page_size, category, is_active)
response schema : RuleSetOut / list[RuleSetOut]
처리 흐름       : router → RuleSetRepository → rule_sets 테이블
사용 테이블     : rule_sets
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.schemas.enums import RuleCategory
from app.api.schemas.rule import RuleSetOut
from app.db.session import get_db
from app.repositories.rule_set_repository import RuleSetRepository

router = APIRouter()


@router.get("", response_model=list[RuleSetOut], summary="RuleSet 목록 조회")
def list_rule_sets(
    category: RuleCategory | None = Query(None, description="카테고리 필터"),
    is_active: bool | None = Query(None, description="활성화 여부 필터"),
    page: int = Query(1, ge=1, description="페이지 번호"),
    page_size: int = Query(20, ge=1, le=100, description="페이지 크기"),
    db: Session = Depends(get_db),
) -> list[RuleSetOut]:
    """
    RuleSet 목록을 반환한다.
    - category: 자료집 4부 구조 필터 (선택)
    - is_active: 활성화 여부 필터 (선택)
    """
    repo = RuleSetRepository(db)
    offset = (page - 1) * page_size
    items = repo.list(category=category, is_active=is_active, offset=offset, limit=page_size)
    return [RuleSetOut.model_validate(item) for item in items]


@router.get("/{rule_set_id}", response_model=RuleSetOut, summary="RuleSet 단건 조회")
def get_rule_set(
    rule_set_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> RuleSetOut:
    """
    rule_set_id 에 해당하는 RuleSet을 반환한다.
    존재하지 않으면 404를 반환한다.
    """
    repo = RuleSetRepository(db)
    item = repo.get_by_id(rule_set_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"RuleSet({rule_set_id}) not found")
    return RuleSetOut.model_validate(item)
