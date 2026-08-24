from dataclasses import dataclass, field


@dataclass(slots=True)
class ParsedDocument:
    text: str
    meta: dict[str, str | int] = field(default_factory=dict)
