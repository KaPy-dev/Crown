import uuid
from typing import Literal

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=50)
    document_ids: list[uuid.UUID] | None = None
    mode: Literal["hybrid", "vector", "fts"] = "hybrid"


class SearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    heading_path: str
    ord: int
    text: str
    similarity: float | None
    fts_score: float | None
    vector_rank: int | None
    fts_rank: int | None
    rrf_score: float


class SearchResponse(BaseModel):
    question: str
    mode: str
    hits: list[SearchHit]
    top_similarity: float
    vector_candidates: int
    fts_candidates: int
    elapsed_ms: int


class QueryRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=20)
    document_ids: list[uuid.UUID] | None = None


class CitationRead(BaseModel):
    index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    heading_path: str
    snippet: str
    similarity: float | None
    rrf_score: float


class QueryResponse(BaseModel):
    question: str
    answer: str
    refused: bool
    refusal_reason: str | None
    citations: list[CitationRead]
    top_similarity: float
    llm_provider: str
    llm_model: str
    retrieval_ms: int
    generation_ms: int
    total_ms: int
