import asyncio
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)


class SentenceTransformerEmbedder:
    name = "sentence-transformers"

    def __init__(self, model_name: str, dim: int, batch_size: int) -> None:
        self.model_name = model_name
        self.dim = dim
        self.batch_size = batch_size
        self._model: Any | None = None
        self._lock = asyncio.Lock()

    async def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        async with self._lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load)
        return self._model

    def _load(self) -> Any:
        from sentence_transformers import SentenceTransformer

        logger.info("embedder.loading", model=self.model_name)
        model = SentenceTransformer(self.model_name, device="cpu")
        reported = model.get_sentence_embedding_dimension()
        if reported is None:
            raise ValueError(f"model {self.model_name} does not report an embedding dimension")
        actual = int(reported)
        if actual != self.dim:
            raise ValueError(f"embedding dim mismatch: model={actual} configured={self.dim}")
        logger.info("embedder.loaded", model=self.model_name, dim=actual)
        return model

    def _encode(self, model: Any, texts: list[str]) -> list[list[float]]:
        vectors = model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [vector.tolist() for vector in vectors]

    async def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = await self._get_model()
        prefixed = [f"passage: {text}" for text in texts]
        return await asyncio.to_thread(self._encode, model, prefixed)

    async def embed_query(self, text: str) -> list[float]:
        model = await self._get_model()
        vectors = await asyncio.to_thread(self._encode, model, [f"query: {text}"])
        return vectors[0]

    async def warmup(self) -> None:
        await self.embed_query("warmup")
