import io
import re

from app.adapters.parsers.base import ParsedDocument
from app.adapters.parsers.text import _normalize


def _dehyphenate(text: str) -> str:
    return re.sub(r"(\w)-\n(\w)", r"\1\2", text)


def parse_pdf(payload: bytes) -> ParsedDocument:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(payload))
    pages: list[str] = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        pages.append(_dehyphenate(extracted))
    text = _normalize("\n\n".join(pages))
    if not text:
        raise ValueError("pdf contains no extractable text layer")
    return ParsedDocument(text=text, meta={"pages": len(reader.pages)})
