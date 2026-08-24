import time
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.embeddings import get_embedder
from app.core.config import settings
from app.db.repositories import ChunkRepository, RetrievedChunk


@dataclass(slots=True)
class RetrievalResult:
    chunks: list[RetrievedChunk]
    top_similarity: float
    vector_hits: int
    fts_hits: int
    elapsed_ms: int


def reciprocal_rank_fusion(
    rankings: list[list[RetrievedChunk]], rrf_k: int
) -> list[RetrievedChunk]:
    merged: dict[uuid.UUID, RetrievedChunk] = {}
    scores: dict[uuid.UUID, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking, start=1):
            existing = merged.get(item.chunk_id)
            if existing is None:
                merged[item.chunk_id] = item
            else:
                if item.similarity is not None:
                    existing.similarity = item.similarity
                    existing.vector_rank = item.vector_rank
                if item.fts_score is not None:
                    existing.fts_score = item.fts_score
                    existing.fts_rank = item.fts_rank
            scores[item.chunk_id] = scores.get(item.chunk_id, 0.0) + 1.0 / (rrf_k + position)
    for chunk_id, score in scores.items():
        merged[chunk_id].rrf_score = score
    return sorted(
        merged.values(),
        key=lambda item: (item.rrf_score, item.similarity or 0.0),
        reverse=True,
    )


class RetrievalService:
    def __init__(self, session: AsyncSession) -> None:
        self.chunks = ChunkRepository(session)
        self.embedder = get_embedder()

    async def retrieve(
        self,
        question: str,
        top_k: int | None = None,
        document_ids: list[uuid.UUID] | None = None,
        mode: str = "hybrid",
    ) -> RetrievalResult:
        started = time.perf_counter()
        final_k = top_k or settings.retrieval_final_top_k

        vector_hits: list[RetrievedChunk] = []
        fts_hits: list[RetrievedChunk] = []

        if mode in {"hybrid", "vector"}:
            query_vector = await self.embedder.embed_query(question)
            vector_hits = await self.chunks.search_vector(
                query_vector=query_vector,
                top_k=settings.retrieval_vector_top_k,
                document_ids=document_ids,
            )
        if mode in {"hybrid", "fts"}:
            fts_hits = await self.chunks.search_fts(
                question=question,
                top_k=settings.retrieval_fts_top_k,
                language=settings.fts_language,
                document_ids=document_ids,
            )

        rankings = [ranking for ranking in (vector_hits, fts_hits) if ranking]
        fused = reciprocal_rank_fusion(rankings, settings.rrf_k) if rankings else []
        selected = fused[:final_k]
        top_similarity = max((item.similarity or 0.0 for item in fused), default=0.0)

        return RetrievalResult(
            chunks=selected,
            top_similarity=top_similarity,
            vector_hits=len(vector_hits),
            fts_hits=len(fts_hits),
            elapsed_ms=int((time.perf_counter() - started) * 1000),
        )
