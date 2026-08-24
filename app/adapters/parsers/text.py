import re

from app.adapters.parsers.base import ParsedDocument


def _normalize(raw: str) -> str:
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace(" ", " ").replace("﻿", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_text(payload: bytes) -> ParsedDocument:
    for encoding in ("utf-8", "cp1251", "latin-1"):
        try:
            raw = payload.decode(encoding)
        except UnicodeDecodeError:
            continue
        return ParsedDocument(text=_normalize(raw), meta={"encoding": encoding})
    raise ValueError("unable to decode text payload")
