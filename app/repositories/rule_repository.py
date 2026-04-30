# app/repositories/rule_repository.py
from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.schemas.enums import RuleCategory, RuleConfidence
from app.models.rule import Rule, RuleExample, RuleException, RuleSynonym


class RuleRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def _base_query(self):
        return select(Rule).options(
            joinedload(Rule.examples),
            joinedload(Rule.exceptions),
            joinedload(Rule.synonyms),
        )

    def get_by_id(self, rule_id: uuid.UUID) -> Rule | None:
        stmt = self._base_query().where(Rule.id == rule_id)
        return self._db.scalars(stmt).first()

    def list(
        self,
        rule_set_id: uuid.UUID | None = None,
        category: RuleCategory | None = None,
        needs_review: bool | None = None,
        is_active: bool | None = None,
        confidence: RuleConfidence | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Rule]:
        stmt = self._base_query()
        if rule_set_id is not None:
            stmt = stmt.where(Rule.rule_set_id == rule_set_id)
        if category is not None:
            stmt = stmt.where(Rule.category == category.value)
        if needs_review is not None:
            stmt = stmt.where(Rule.needs_review == needs_review)
        if is_active is not None:
            stmt = stmt.where(Rule.is_active == is_active)
        if confidence is not None:
            stmt = stmt.where(Rule.confidence == confidence.value)
        stmt = stmt.order_by(Rule.priority.asc(), Rule.created_at.desc()).offset(offset).limit(limit)
        return list(self._db.scalars(stmt).unique().all())

    def search(
        self,
        q: str,
        category: RuleCategory | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Rule]:
        like_q = f"%{q}%"
        stmt = self._base_query().where(
            or_(
                Rule.wrong_pattern.ilike(like_q),
                Rule.description.ilike(like_q),
            )
        )
        if category is not None:
            stmt = stmt.where(Rule.category == category.value)
        stmt = stmt.order_by(Rule.priority.asc()).offset(offset).limit(limit)
        return list(self._db.scalars(stmt).unique().all())

    def create(self, rule: Rule) -> Rule:
        self._db.add(rule)
        self._db.flush()
        self._db.refresh(rule)
        return rule

    def bulk_create(self, rules: list[Rule]) -> list[Rule]:
        self._db.add_all(rules)
        self._db.flush()
        return rules

    def update(self, rule: Rule) -> Rule:
        self._db.flush()
        self._db.refresh(rule)
        return rule

    def get_by_wrong_pattern(self, wrong_pattern: str, rule_set_id: uuid.UUID) -> Rule | None:
        stmt = (
            self._base_query()
            .where(Rule.wrong_pattern == wrong_pattern)
            .where(Rule.rule_set_id == rule_set_id)
        )
        return self._db.scalars(stmt).first()
