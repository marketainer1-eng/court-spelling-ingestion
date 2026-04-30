# app/api/routes/rule_chunks.py
"""
GET /rule-chunks/search

request schema  : query params (q, rule_set_id, top_k)
response schema : list[RuleChunkOut]
처리 흐름       : router → EmbeddingService(쿼리 임베딩) → RuleChunkRepository(pgvector 검색) → rule_chunks 테이블
사용 테이블     : rule_chunks
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas.rule import RuleChunkOut
from app.db.session import get_db
from app.repositories.rule_chunk_repository import RuleChunkRepository
from app.services.embedding_service import EmbeddingService

router = APIRouter()


@router.get("/search", response_model=list[RuleChunkOut], summary="RAG 청크 벡터 검색")
def search_rule_chunks(
    q: str = Query(..., min_length=1, description="자연어 질의 (BGE-M3 임베딩 후 코사인 유사도 검색)"),
    rule_set_id: uuid.UUID | None = Query(None, description="특정 RuleSet으로 범위 제한"),
    top_k: int = Query(10, ge=1, le=50, description="반환할 최대 청크 수"),
    db: Session = Depends(get_db),
) -> list[RuleChunkOut]:
    """
    자연어 질의를 BGE-M3으로 임베딩한 후 pgvector HNSW 인덱스로 코사인 유사도 검색한다.

    request:
      - q: str (필수) – 자연어 질의
      - rule_set_id: UUID (선택) – 특정 RuleSet 범위 제한
      - top_k: int (기본 10) – 반환 청크 수

    처리 흐름:
      1. EmbeddingService.embed_query(q) → vector[1024]
      2. RuleChunkRepository.vector_search(embedding, rule_set_id, top_k)
      3. pgvector 코사인 유사도 검색 (HNSW 인덱스 사용)
      4. RuleChunkOut 변환 후 반환

    사용 테이블: rule_chunks
    """
    embedding_svc = EmbeddingService()
    query_vector = embedding_svc.embed_query(q)

    repo = RuleChunkRepository(db)
    items = repo.vector_search(
        query_vector=query_vector,
        rule_set_id=rule_set_id,
        top_k=top_k,
    )
    return [RuleChunkOut.model_validate(item) for item in items]
