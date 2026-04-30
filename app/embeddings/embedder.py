# app/embeddings/embedder.py
"""
BGE-M3 임베딩 유틸리티.
EmbeddingService의 저수준 래퍼.
직접 호출보다 EmbeddingService / EmbeddingPipelineService를 통해 사용한다.
"""
from __future__ import annotations

from app.services.embedding_service import EmbeddingService

__all__ = ["EmbeddingService"]
