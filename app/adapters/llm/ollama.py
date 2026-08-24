import httpx

from app.adapters.llm.base import LLMResult, LLMUnavailable
from app.core.logging import get_logger

logger = get_logger(__name__)


class OllamaLLM:
    name = "ollama"

    def __init__(
        self, base_url: str, model: str, temperature: float, max_tokens: int, timeout: float
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResult:
        payload = {
            "model": self.model,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            logger.error("llm.ollama.failed", error=str(exc))
            raise LLMUnavailable(str(exc)) from exc
        text = str(data.get("message", {}).get("content", "")).strip()
        return LLMResult(text=text, model=self.model, provider=self.name)

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except httpx.HTTPError:
            return False
