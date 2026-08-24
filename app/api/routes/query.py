from fastapi import APIRouter, HTTPException, status

from app.adapters.llm import LLMUnavailable
from app.api.deps import SessionDep
from app.schemas.query import CitationRead, QueryRequest, QueryResponse
from app.services.generation import GenerationService

router = APIRouter(tags=["rag"])


@router.post("/query", response_model=QueryResponse)
async def query(payload: QueryRequest, session: SessionDep) -> QueryResponse:
    try:
        result = await GenerationService(session).answer(
            question=payload.question,
            top_k=payload.top_k,
            document_ids=payload.document_ids,
        )
    except LLMUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"llm provider unavailable: {exc}",
        ) from exc

    return QueryResponse(
        question=payload.question,
        answer=result.answer,
        refused=result.refused,
        refusal_reason=result.refusal_reason,
        citations=[
            CitationRead(
                index=citation.index,
                chunk_id=citation.chunk_id,
                document_id=citation.document_id,
                document_title=citation.document_title,
                heading_path=citation.heading_path,
                snippet=citation.snippet,
                similarity=citation.similarity,
                rrf_score=citation.rrf_score,
            )
            for citation in result.citations
        ],
        top_similarity=result.top_similarity,
        llm_provider=result.provider,
        llm_model=result.model,
        retrieval_ms=result.retrieval_ms,
        generation_ms=result.generation_ms,
        total_ms=result.total_ms,
    )
