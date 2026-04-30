# app/repositories/rule_set_repository.py
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.enums import RuleCategory
from app.models.rule import RuleSet


class RuleSetRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, rule_set_id: uuid.UUID) -> RuleSet | None:
        stmt = select(RuleSet).where(RuleSet.id == rule_set_id)
        return self._db.scalars(stmt).first()

    def list(
        self,
        category: RuleCategory | None = None,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[RuleSet]:
        stmt = select(RuleSet)
        if category is not None:
            stmt = stmt.where(RuleSet.category == category.value)
        if is_active is not None:
            stmt = stmt.where(RuleSet.is_active == is_active)
        stmt = stmt.order_by(RuleSet.created_at.desc()).offset(offset).limit(limit)
        return list(self._db.scalars(stmt).all())

    def create(self, rule_set: RuleSet) -> RuleSet:
        self._db.add(rule_set)
        self._db.flush()
        self._db.refresh(rule_set)
        return rule_set

    def update(self, rule_set: RuleSet) -> RuleSet:
        self._db.flush()
        self._db.refresh(rule_set)
        return rule_set
