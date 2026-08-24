from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(slots=True)
class LLMResult:
    text: str
    model: str
    provider: str


class LLMUnavailable(Exception):
    pass


@runtime_checkable
class LLMProvider(Protocol):
    name: str
    model: str

    async def complete(self, system_prompt: str, user_prompt: str) -> LLMResult: ...

    async def health(self) -> bool: ...
