from functools import lru_cache

from app.adapters.embeddings.base import Embedder
from app.adapters.embeddings.sentence_transformer import SentenceTransformerEmbedder
from app.adapters.embeddings.stub import StubEmbedder
from app.core.config import settings


@lru_cache
def get_embedder() -> Embedder:
    if settings.embedding_provider == "stub":
        return StubEmbedder(dim=settings.embedding_dim)
    return SentenceTransformerEmbedder(
        model_name=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
    )


__all__ = ["Embedder", "StubEmbedder", "SentenceTransformerEmbedder", "get_embedder"]
