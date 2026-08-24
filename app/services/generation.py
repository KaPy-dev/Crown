import re
import time
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.llm import LLMUnavailable, get_llm
from app.core.config import settings
from app.core.logging import get_logger
from app.db.models import QueryLog
from app.db.repositories import QueryLogRepository, RetrievedChunk
from app.services.prompts import (
    REFUSAL_TEXT,
    SYSTEM_PROMPT,
    build_context,
    build_user_prompt,
)
from app.services.retrieval import RetrievalService

logger = get_logger(__name__)

CITATION_PATTERN = re.compile(r"\[(\d{1,2})\]")


@dataclass(slots=True)
class Citation:
    index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    heading_path: str
    snippet: str
    similarity: float | None
    rrf_score: float


@dataclass(slots=True)
class Answer:
    answer: str
    refused: bool
    refusal_reason: str | None
    citations: list[Citation]
    top_similarity: float
    retrieval_ms: int
    generation_ms: int
    total_ms: int
    provider: str
    model: str
    debug: dict


def extract_citations(answer: str, max_index: int) -> tuple[list[int], list[int]]:
    seen: list[int] = []
    invalid: list[int] = []
    for raw in CITATION_PATTERN.findall(answer):
        index = int(raw)
        if 1 <= index <= max_index:
            if index not in seen:
                seen.append(index)
        elif index not in invalid:
            invalid.append(index)
    return seen, invalid


def snippet_of(text: str, limit: int = 320) -> str:
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return flat[:limit].rstrip() + "..."


class GenerationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.retrieval = RetrievalService(session)
        self.query_log = QueryLogRepository(session)
        self.llm = get_llm()

    async def answer(
        self,
        question: str,
        top_k: int | None = None,
        document_ids: list[uuid.UUID] | None = None,
    ) -> Answer:
        started = time.perf_counter()
        retrieved = await self.retrieval.retrieve(
            question=question, top_k=top_k, document_ids=document_ids
        )

        if not retrieved.chunks:
            return await self._refuse(
                question, retrieved.top_similarity, retrieved.elapsed_ms, started, "no_matches", {}
            )

        if retrieved.top_similarity < settings.similarity_threshold:
            return await self._refuse(
                question,
                retrieved.top_similarity,
                retrieved.elapsed_ms,
                started,
                "below_similarity_threshold",
                {"threshold": settings.similarity_threshold},
            )

        fragments = [
            (index, item.document_title, item.heading_path, item.text)
            for index, item in enumerate(retrieved.chunks, start=1)
        ]
        user_prompt = build_user_prompt(question, build_context(fragments))

        generation_started = time.perf_counter()
        try:
            result = await self.llm.complete(SYSTEM_PROMPT, user_prompt)
        except LLMUnavailable as exc:
            logger.error("generation.llm_unavailable", error=str(exc))
            raise
        generation_ms = int((time.perf_counter() - generation_started) * 1000)

        text = result.text.strip()
        used, invalid = extract_citations(text, len(retrieved.chunks))

        if not text or text.lower().startswith(REFUSAL_TEXT.lower()[:20]):
            return await self._refuse(
                question,
                retrieved.top_similarity,
                retrieved.elapsed_ms,
                started,
                "model_refused",
                {"generation_ms": generation_ms},
                provider=result.provider,
                model=result.model,
            )

        if invalid or not used:
            logger.warning(
                "generation.citations_invalid", invalid=invalid, used=used, question=question
            )
            return await self._refuse(
                question,
                retrieved.top_similarity,
                retrieved.elapsed_ms,
                started,
                "unverifiable_citations",
                {"invalid_citations": invalid, "raw_answer": text[:1000]},
                provider=result.provider,
                model=result.model,
            )

        citations = [self._to_citation(index, retrieved.chunks[index - 1]) for index in used]
        total_ms = int((time.perf_counter() - started) * 1000)

        await self.query_log.add(
            QueryLog(
                question=question,
                answer=text,
                refused=False,
                cited_chunk_ids=[citation.chunk_id for citation in citations],
                top_similarity=retrieved.top_similarity,
                llm_provider=result.provider,
                llm_model=result.model,
                retrieval_ms=retrieved.elapsed_ms,
                generation_ms=generation_ms,
                total_ms=total_ms,
                debug={
                    "vector_hits": retrieved.vector_hits,
                    "fts_hits": retrieved.fts_hits,
                    "candidates": len(retrieved.chunks),
                },
            )
        )

        return Answer(
            answer=text,
            refused=False,
            refusal_reason=None,
            citations=citations,
            top_similarity=retrieved.top_similarity,
            retrieval_ms=retrieved.elapsed_ms,
            generation_ms=generation_ms,
            total_ms=total_ms,
            provider=result.provider,
            model=result.model,
            debug={"vector_hits": retrieved.vector_hits, "fts_hits": retrieved.fts_hits},
        )

    def _to_citation(self, index: int, chunk: RetrievedChunk) -> Citation:
        return Citation(
            index=index,
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            document_title=chunk.document_title,
            heading_path=chunk.heading_path,
            snippet=snippet_of(chunk.text),
            similarity=chunk.similarity,
            rrf_score=chunk.rrf_score,
        )

    async def _refuse(
        self,
        question: str,
        top_similarity: float,
        retrieval_ms: int,
        started: float,
        reason: str,
        debug: dict,
        provider: str = "",
        model: str = "",
    ) -> Answer:
        total_ms = int((time.perf_counter() - started) * 1000)
        await self.query_log.add(
            QueryLog(
                question=question,
                answer=REFUSAL_TEXT,
                refused=True,
                refusal_reason=reason,
                cited_chunk_ids=[],
                top_similarity=top_similarity,
                llm_provider=provider or self.llm.name,
                llm_model=model or self.llm.model,
                retrieval_ms=retrieval_ms,
                generation_ms=0,
                total_ms=total_ms,
                debug=debug,
            )
        )
        return Answer(
            answer=REFUSAL_TEXT,
            refused=True,
            refusal_reason=reason,
            citations=[],
            top_similarity=top_similarity,
            retrieval_ms=retrieval_ms,
            generation_ms=0,
            total_ms=total_ms,
            provider=provider or self.llm.name,
            model=model or self.llm.model,
            debug=debug,
        )
