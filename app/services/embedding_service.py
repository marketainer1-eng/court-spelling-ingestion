# app/services/embedding_service.py
"""
RAG용 임베딩 생성 및 적재 서비스.

임베딩 모델: BGE-M3 (BAAI/bge-m3, dim=1024)
선택 근거:
  - 한국어·영어·한자 혼용 법률 텍스트에 대한 다국어 지원
  - 단일 모델로 dense/sparse/colbert retrieval 지원
  - 법률 도메인 벤치마크에서 한국어 최고 수준 성능
  - 스택 변경 금지 원칙에 따라 변경 불가
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.rule import RuleChunk
from app.repositories.rule_chunk_repository import RuleChunkRepository
from app.repositories.rule_repository import RuleRepository

logger = get_logger(__name__)
settings = get_settings()


class EmbeddingService:
    """BGE-M3 기반 임베딩 생성 서비스."""

    def __init__(self) -> None:
        self._model = None  # lazy load

    def _load_model(self):
        if self._model is None:
            logger.info(
                "embedding.loading_model",
                model=settings.EMBEDDING_MODEL,
                device=settings.EMBEDDING_DEVICE,
            )
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(
                settings.EMBEDDING_MODEL,
                device=settings.EMBEDDING_DEVICE,
            )
            logger.info("embedding.model_loaded", model=settings.EMBEDDING_MODEL)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """
        텍스트 리스트를 BGE-M3으로 임베딩.

        Args:
            texts: 임베딩할 텍스트 목록 (빈 문자열 금지)

        Returns:
            list[list[float]] – 각 텍스트의 임베딩 벡터 (dim=1024)
        """
        if not texts:
            return []
        model = self._load_model()
        embeddings = model.encode(
            texts,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
            show_progress_bar=True,
            normalize_embeddings=True,  # 코사인 유사도 검색 최적화
        )
        return [emb.tolist() for emb in embeddings]

    def embed_query(self, query: str) -> list[float]:
        """
        단일 쿼리 임베딩 (RAG 검색용).

        Args:
            query: 검색 질의

        Returns:
            list[float] – 임베딩 벡터 (dim=1024)
        """
        result = self.embed_texts([query])
        return result[0]


class EmbeddingPipelineService:
    """룰 데이터를 청크로 분할하고 임베딩을 생성하여 DB에 적재."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._rule_repo = RuleRepository(db)
        self._chunk_repo = RuleChunkRepository(db)
        self._embedder = EmbeddingService()

    def build_embeddings(
        self,
        job_id: uuid.UUID,
        rule_set_id: uuid.UUID | None = None,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> dict:
        """
        룰 데이터를 청크로 분할하고 BGE-M3 임베딩을 생성하여 rule_chunks 테이블에 적재.

        처리 흐름:
          1. rule_set_id 또는 job_id 기준으로 룰 목록 조회
          2. 각 룰을 chunk_size 기준으로 분할
          3. BGE-M3 임베딩 생성 (batch)
          4. rule_chunks 테이블에 저장 (기존 청크 삭제 후 재생성 – idempotent)

        Args:
            job_id: 대상 IngestJob UUID
            rule_set_id: 특정 RuleSet만 처리 (None이면 job_id 전체)
            chunk_size: 청크 최대 문자 수
            chunk_overlap: 청크 간 겹침 문자 수

        Returns:
            {"total_rules": int, "total_chunks": int, "embedded_chunks": int}
        """
        from app.repositories.rule_set_repository import RuleSetRepository
        from app.repositories.ingest_job_repository import IngestJobRepository

        ingest_repo = IngestJobRepository(self._db)
        job = ingest_repo.get_by_id(job_id)
        if job is None:
            raise ValueError(f"IngestJob({job_id}) not found")

        rule_set_repo = RuleSetRepository(self._db)
        if rule_set_id is not None:
            rule_sets = [rule_set_repo.get_by_id(rule_set_id)]
            rule_sets = [rs for rs in rule_sets if rs is not None]
        else:
            rule_sets = rule_set_repo.list(offset=0, limit=1000)
            rule_sets = [rs for rs in rule_sets if rs.ingest_job_id == job_id]

        if not rule_sets:
            raise ValueError(f"처리할 RuleSet 없음 (job_id={job_id})")

        total_rules = 0
        all_chunks: list[RuleChunk] = []

        for rs in rule_sets:
            # 기존 청크 삭제 (idempotent)
            deleted = self._chunk_repo.delete_by_rule_set_id(rs.id)
            if deleted:
                logger.info(
                    "embedding.chunks_deleted",
                    rule_set_id=str(rs.id),
                    count=deleted,
                )

            rules = self._rule_repo.list(
                rule_set_id=rs.id, offset=0, limit=100000
            )
            total_rules += len(rules)

            for rule in rules:
                chunks = self._build_rule_chunks(
                    rule=rule,
                    rule_set_id=rs.id,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                )
                all_chunks.extend(chunks)

        logger.info(
            "embedding.chunks_prepared",
            total_chunks=len(all_chunks),
        )

        # 배치 임베딩
        texts = [c.chunk_text for c in all_chunks]
        if texts:
            embeddings = self._embedder.embed_texts(texts)
            now = datetime.now(timezone.utc)
            for chunk, emb in zip(all_chunks, embeddings):
                chunk.embedding = emb
                chunk.embedding_at = now

        # DB 저장
        self._chunk_repo.bulk_create(all_chunks)
        self._db.commit()

        result = {
            "job_id": str(job_id),
            "total_rules": total_rules,
            "total_chunks": len(all_chunks),
            "embedded_chunks": len([c for c in all_chunks if c.embedding is not None]),
        }
        logger.info("embedding.completed", **result)
        return result

    def _build_rule_chunks(
        self,
        rule,
        rule_set_id: uuid.UUID,
        chunk_size: int,
        chunk_overlap: int,
    ) -> list[RuleChunk]:
        """
        단일 룰에서 청크 목록 생성.
        청크 텍스트 = description + rationale + examples (원문 그대로).
        """
        parts = [
            f"[룰] {rule.wrong_pattern}",
            f"[설명] {rule.description}",
        ]
        if rule.right_pattern:
            parts.append(f"[교정] {rule.right_pattern}")
        if rule.rationale:
            parts.append(f"[근거] {rule.rationale}")
        for ex in rule.examples:
            parts.append(f"[예문:{ex.kind.value}] {ex.text}")
        for syn in rule.synonyms:
            parts.append(f"[유사표현] {syn.synonym}")

        full_text = "\n".join(parts)

        # 슬라이딩 윈도우 분할
        chunks_texts = []
        start = 0
        while start < len(full_text):
            end = min(start + chunk_size, len(full_text))
            chunks_texts.append(full_text[start:end])
            if end == len(full_text):
                break
            start += chunk_size - chunk_overlap

        return [
            RuleChunk(
                id=uuid.uuid4(),
                rule_id=rule.id,
                rule_set_id=rule_set_id,
                chunk_text=ct,
                chunk_index=i,
                source_page=rule.source_page,
                embedding_model=settings.EMBEDDING_MODEL,
                metadata_json={
                    "wrong_pattern": rule.wrong_pattern,
                    "category": rule.category.value,
                    "source_section": rule.source_section,
                },
            )
            for i, ct in enumerate(chunks_texts)
        ]
