import re

from app.adapters.llm.base import LLMResult


class StubLLM:
    name = "stub"

    def __init__(self, model: str = "stub-extractive") -> None:
        self.model = model

    def _first_fragment(self, user_prompt: str) -> tuple[int, str]:
        blocks = re.findall(r"\[(\d+)\][^\n]*\n(.*?)(?=\n\[\d+\]|\Z)", user_prompt, re.S)
        if not blocks:
            return 1, ""
        index, body = blocks[0]
        return int(index), body.strip()

    def _condense(self, body: str, limit: int = 600) -> str:
        text = " ".join(body.split())
        if len(text) <= limit:
            return text
        cut = text[:limit]
        boundary = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"))
        if boundary > limit // 2:
            return cut[: boundary + 1]
        return cut.rstrip() + "..."

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResult:
        index, body = self._first_fragment(user_prompt)
        if not body:
            return LLMResult(
                text="В базе знаний нет ответа на этот вопрос.",
                model=self.model,
                provider=self.name,
            )
        text = f"{self._condense(body)} [{index}]"
        return LLMResult(text=text, model=self.model, provider=self.name)

    async def health(self) -> bool:
        return True
