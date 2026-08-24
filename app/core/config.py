from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "tender-rag"
    log_level: str = "INFO"
    log_json: bool = True

    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "rag"
    postgres_password: str = "rag"
    postgres_db: str = "rag"

    redis_url: str = "redis://redis:6379/0"

    storage_dir: Path = Path("/data/raw")
    max_upload_bytes: int = 20 * 1024 * 1024

    embedding_provider: Literal["sentence-transformers", "stub"] = "sentence-transformers"
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_dim: int = 384
    embedding_batch_size: int = 32

    llm_provider: Literal["ollama", "openai", "stub"] = "stub"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_temperature: float = 0.1
    llm_max_tokens: int = 700
    llm_timeout: float = 180.0
    ollama_url: str = "http://ollama:11434"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"

    chunk_max_chars: int = 1200
    chunk_overlap_chars: int = 180
    chunk_min_chars: int = 120

    retrieval_vector_top_k: int = 20
    retrieval_fts_top_k: int = 20
    retrieval_final_top_k: int = 6
    rrf_k: int = 60
    similarity_threshold: float = 0.85
    fts_language: str = "russian"

    ingest_mode: Literal["async", "sync"] = "async"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
