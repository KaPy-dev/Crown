import re
from dataclasses import dataclass

MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+){0,4})\.?\s+(\S.{0,150})$")
NAMED_HEADING = re.compile(
    r"^(раздел|глава|статья|приложение|часть)\s+" r"([0-9IVXLC]+(?:\.[0-9]+)*)\.?\s*(.*)$",
    re.IGNORECASE,
)
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?…])\s+(?=[«\"(\[A-ZА-ЯЁ0-9])")
TOP_LEVEL_NAMES = {"раздел", "глава", "часть", "приложение"}


@dataclass(slots=True)
class TextChunk:
    ord: int
    text: str
    heading_path: str
    char_start: int
    char_end: int
    token_estimate: int


@dataclass(slots=True)
class Block:
    text: str
    heading_path: str
    char_start: int
    char_end: int


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def _detect_heading(line: str) -> tuple[int, str] | None:
    stripped = line.strip()
    if not stripped or len(stripped) > 200:
        return None
    md = MD_HEADING.match(stripped)
    if md:
        return len(md.group(1)), md.group(2).strip()
    named = NAMED_HEADING.match(stripped)
    if named:
        keyword = named.group(1).lower()
        level = 1 if keyword in TOP_LEVEL_NAMES else 2
        tail = named.group(3).strip()
        title = f"{named.group(1).capitalize()} {named.group(2)}"
        return level, f"{title}. {tail}" if tail else title
    numbered = NUMBERED_HEADING.match(stripped)
    if numbered and not stripped.endswith((".", ";", ",")):
        depth = numbered.group(1).count(".") + 1
        return min(depth, 6), stripped
    return None


def _split_sentences(text: str) -> list[str]:
    parts = [part.strip() for part in SENTENCE_BOUNDARY.split(text)]
    return [part for part in parts if part]


def _hard_split(text: str, limit: int) -> list[str]:
    sentences = _split_sentences(text)
    pieces: list[str] = []
    buffer = ""
    for sentence in sentences:
        candidate = f"{buffer} {sentence}".strip()
        if buffer and len(candidate) > limit:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer = candidate
        while len(buffer) > limit:
            pieces.append(buffer[:limit].rstrip())
            buffer = buffer[limit:].lstrip()
    if buffer:
        pieces.append(buffer)
    return pieces or [text[:limit]]


def _collect_blocks(text: str) -> list[Block]:
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    buffer_lines: list[str] = []
    buffer_start = 0
    offset = 0

    def flush(end: int) -> None:
        nonlocal buffer_lines, buffer_start
        body = "\n".join(buffer_lines).strip()
        if body:
            blocks.append(
                Block(
                    text=body,
                    heading_path=" → ".join(title for _, title in stack),
                    char_start=buffer_start,
                    char_end=end,
                )
            )
        buffer_lines = []

    for line in text.split("\n"):
        line_start = offset
        offset += len(line) + 1
        heading = _detect_heading(line)
        if heading is not None:
            flush(line_start)
            level, title = heading
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            buffer_start = offset
            continue
        if not line.strip():
            flush(line_start)
            buffer_start = offset
            continue
        if not buffer_lines:
            buffer_start = line_start
        buffer_lines.append(line)

    flush(offset)
    return blocks


def chunk_text(
    text: str,
    max_chars: int = 1200,
    overlap_chars: int = 180,
    min_chars: int = 120,
) -> list[TextChunk]:
    if not text.strip():
        return []

    blocks = _collect_blocks(text)
    if not blocks:
        blocks = [Block(text=text.strip(), heading_path="", char_start=0, char_end=len(text))]

    grouped: list[Block] = []
    for block in blocks:
        if len(block.text) <= max_chars:
            grouped.append(block)
            continue
        cursor = block.char_start
        for piece in _hard_split(block.text, max_chars):
            grouped.append(
                Block(
                    text=piece,
                    heading_path=block.heading_path,
                    char_start=cursor,
                    char_end=cursor + len(piece),
                )
            )
            cursor += len(piece)

    merged: list[Block] = []
    for block in grouped:
        if (
            merged
            and merged[-1].heading_path == block.heading_path
            and len(merged[-1].text) + len(block.text) + 2 <= max_chars
        ):
            previous = merged[-1]
            merged[-1] = Block(
                text=f"{previous.text}\n\n{block.text}",
                heading_path=previous.heading_path,
                char_start=previous.char_start,
                char_end=block.char_end,
            )
        else:
            merged.append(block)

    compacted: list[Block] = []
    for block in merged:
        if (
            compacted
            and len(block.text) < min_chars
            and compacted[-1].heading_path == block.heading_path
        ):
            previous = compacted[-1]
            compacted[-1] = Block(
                text=f"{previous.text}\n\n{block.text}",
                heading_path=previous.heading_path,
                char_start=previous.char_start,
                char_end=block.char_end,
            )
        else:
            compacted.append(block)

    chunks: list[TextChunk] = []
    for index, block in enumerate(compacted):
        prefix = ""
        if overlap_chars > 0 and index > 0:
            previous = compacted[index - 1]
            if previous.heading_path == block.heading_path:
                tail = ""
                for sentence in reversed(_split_sentences(previous.text)):
                    candidate = f"{sentence} {tail}".strip()
                    if len(candidate) > overlap_chars:
                        break
                    tail = candidate
                if not tail:
                    tail = previous.text[-overlap_chars:]
                    space = tail.find(" ")
                    if space > 0:
                        tail = tail[space + 1 :]
                prefix = tail.strip()
        body = f"{prefix}\n\n{block.text}".strip() if prefix else block.text
        chunks.append(
            TextChunk(
                ord=index,
                text=body,
                heading_path=block.heading_path,
                char_start=block.char_start,
                char_end=block.char_end,
                token_estimate=estimate_tokens(body),
            )
        )
    return chunks
