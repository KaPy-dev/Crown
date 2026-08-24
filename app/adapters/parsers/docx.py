import io

from app.adapters.parsers.base import ParsedDocument
from app.adapters.parsers.text import _normalize


def parse_docx(payload: bytes) -> ParsedDocument:
    from docx import Document as DocxDocument

    document = DocxDocument(io.BytesIO(payload))
    lines: list[str] = []
    for paragraph in document.paragraphs:
        style = ((paragraph.style.name if paragraph.style is not None else "") or "").lower()
        content = paragraph.text.strip()
        if not content:
            continue
        if style.startswith("heading"):
            level = "".join(character for character in style if character.isdigit()) or "1"
            lines.append(f"{'#' * min(int(level), 6)} {content}")
        else:
            lines.append(content)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                lines.append(" | ".join(cells))
    text = _normalize("\n\n".join(lines))
    if not text:
        raise ValueError("docx contains no text")
    return ParsedDocument(text=text, meta={"paragraphs": len(document.paragraphs)})
