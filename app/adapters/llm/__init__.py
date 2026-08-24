from functools import lru_cache

from app.adapters.llm.base import LLMProvider, LLMResult, LLMUnavailable
from app.adapters.llm.ollama import OllamaLLM
from app.adapters.llm.openai import OpenAILLM
from app.adapters.llm.stub import StubLLM
from app.core.config import settings


@lru_cache
def get_llm() -> LLMProvider:
    if settings.llm_provider == "ollama":
        return OllamaLLM(
            base_url=settings.ollama_url,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout,
        )
    if settings.llm_provider == "openai":
        return OpenAILLM(
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout=settings.llm_timeout,
        )
    return StubLLM()


__all__ = ["LLMProvider", "LLMResult", "LLMUnavailable", "get_llm", "StubLLM"]
