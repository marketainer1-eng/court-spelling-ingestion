# app/repositories/rule_chunk_repository.py
from __future__ import annotations

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.rule import RuleChunk


class RuleChunkRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def vector_search(
        self,
        query_vector: list[float],
        rule_set_id: uuid.UUID | None = None,
        top_k: int = 10,
    ) -> list[RuleChunk]:
        """
        pgvector 코사인 유사도 검색.
        HNSW 인덱스(idx_rule_chunks_embedding) 사용.
        """
        vec_literal = "[" + ",".join(str(v) for v in query_vector) + "]"
        base_sql = """
            SELECT id FROM rule_chunks
            WHERE embedding IS NOT NULL
            {filter}
            ORDER BY embedding <=> :vec ::vector
            LIMIT :top_k
        """
        filter_clause = ""
        params: dict = {"vec": vec_literal, "top_k": top_k}
        if rule_set_id is not None:
            filter_clause = "AND rule_set_id = :rule_set_id"
            params["rule_set_id"] = str(rule_set_id)

        sql = base_sql.format(filter=filter_clause)
        rows = self._db.execute(text(sql), params).fetchall()
        ids = [row[0] for row in rows]
        if not ids:
            return []

        stmt = select(RuleChunk).where(RuleChunk.id.in_(ids))
        chunks = {c.id: c for c in self._db.scalars(stmt).all()}
        # 원래 순서 유지
        return [chunks[i] for i in ids if i in chunks]

    def create(self, chunk: RuleChunk) -> RuleChunk:
        self._db.add(chunk)
        self._db.flush()
        self._db.refresh(chunk)
        return chunk

    def bulk_create(self, chunks: list[RuleChunk]) -> list[RuleChunk]:
        self._db.add_all(chunks)
        self._db.flush()
        return chunks

    def get_by_rule_id(self, rule_id: uuid.UUID) -> list[RuleChunk]:
        stmt = select(RuleChunk).where(RuleChunk.rule_id == rule_id)
        return list(self._db.scalars(stmt).all())

    def delete_by_rule_set_id(self, rule_set_id: uuid.UUID) -> int:
        stmt = select(RuleChunk).where(RuleChunk.rule_set_id == rule_set_id)
        chunks = list(self._db.scalars(stmt).all())
        for c in chunks:
            self._db.delete(c)
        self._db.flush()
        return len(chunks)
