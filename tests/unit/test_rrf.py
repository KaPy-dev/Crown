import uuid

from app.db.repositories import RetrievedChunk
from app.services.retrieval import reciprocal_rank_fusion


def make(similarity=None, fts=None, vrank=None, frank=None, chunk_id=None):
    return RetrievedChunk(
        chunk_id=chunk_id or uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="doc",
        ord=0,
        text="text",
        heading_path="",
        similarity=similarity,
        fts_score=fts,
        vector_rank=vrank,
        fts_rank=frank,
    )


def test_item_present_in_both_rankings_wins():
    shared = uuid.uuid4()
    vector = [
        make(similarity=0.8, vrank=1, chunk_id=uuid.uuid4()),
        make(similarity=0.7, vrank=2, chunk_id=shared),
    ]
    fts = [make(fts=0.5, frank=1, chunk_id=shared)]
    fused = reciprocal_rank_fusion([vector, fts], rrf_k=60)
    assert fused[0].chunk_id == shared


def test_scores_are_descending():
    vector = [make(similarity=0.9 - i / 10, vrank=i + 1) for i in range(5)]
    fused = reciprocal_rank_fusion([vector], rrf_k=60)
    scores = [item.rrf_score for item in fused]
    assert scores == sorted(scores, reverse=True)


def test_merged_item_keeps_both_signals():
    shared = uuid.uuid4()
    fused = reciprocal_rank_fusion(
        [
            [make(similarity=0.77, vrank=1, chunk_id=shared)],
            [make(fts=0.42, frank=1, chunk_id=shared)],
        ],
        rrf_k=60,
    )
    assert fused[0].similarity == 0.77
    assert fused[0].fts_score == 0.42


def test_empty_input():
    assert reciprocal_rank_fusion([], rrf_k=60) == []
