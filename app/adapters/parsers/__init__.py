from pathlib import Path

from app.adapters.parsers.base import ParsedDocument
from app.adapters.parsers.docx import parse_docx
from app.adapters.parsers.pdf import parse_pdf
from app.adapters.parsers.text import parse_text

EXTENSION_MIME = {
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

SUPPORTED_MIMES = set(EXTENSION_MIME.values())


def resolve_mime(filename: str, declared: str | None) -> str:
    extension = Path(filename).suffix.lower()
    if extension in EXTENSION_MIME:
        return EXTENSION_MIME[extension]
    if declared in SUPPORTED_MIMES:
        return declared
    raise ValueError(f"unsupported file type: {filename}")


def parse(payload: bytes, mime: str) -> ParsedDocument:
    if mime == "application/pdf":
        return parse_pdf(payload)
    if mime.endswith("wordprocessingml.document"):
        return parse_docx(payload)
    if mime in {"text/plain", "text/markdown"}:
        return parse_text(payload)
    raise ValueError(f"unsupported mime: {mime}")


__all__ = ["ParsedDocument", "parse", "resolve_mime", "SUPPORTED_MIMES", "EXTENSION_MIME"]
