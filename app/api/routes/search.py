from fastapi import APIRouter

from app.api.deps import SessionDep
from app.schemas.query import SearchHit, SearchRequest, SearchResponse
from app.services.retrieval import RetrievalService

router = APIRouter(tags=["retrieval"])


@router.post("/search", response_model=SearchResponse)
async def search(payload: SearchRequest, session: SessionDep) -> SearchResponse:
    result = await RetrievalService(session).retrieve(
        question=payload.question,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        mode=payload.mode,
    )
    return SearchResponse(
        question=payload.question,
        mode=payload.mode,
        hits=[
            SearchHit(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                document_title=item.document_title,
                heading_path=item.heading_path,
                ord=item.ord,
                text=item.text,
                similarity=item.similarity,
                fts_score=item.fts_score,
                vector_rank=item.vector_rank,
                fts_rank=item.fts_rank,
                rrf_score=item.rrf_score,
            )
            for item in result.chunks
        ],
        top_similarity=result.top_similarity,
        vector_candidates=result.vector_hits,
        fts_candidates=result.fts_hits,
        elapsed_ms=result.elapsed_ms,
    )
