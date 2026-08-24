import httpx

from app.adapters.llm.base import LLMResult, LLMUnavailable
from app.core.logging import get_logger

logger = get_logger(__name__)


class OpenAILLM:
    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResult:
        if not self.api_key:
            raise LLMUnavailable("OPENAI_API_KEY is not set")
        payload = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions", json=payload, headers=headers
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            logger.error("llm.openai.failed", error=str(exc))
            raise LLMUnavailable(str(exc)) from exc
        text = str(data["choices"][0]["message"]["content"]).strip()
        return LLMResult(text=text, model=self.model, provider=self.name)

    async def health(self) -> bool:
        return bool(self.api_key)
