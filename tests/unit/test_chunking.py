from app.services.chunking import chunk_text, estimate_tokens

SAMPLE = """# Регламент

## Раздел 2. Пороговые значения

### 2.1. Прямая закупка
Прямая закупка допускается при цене не более 500 000 рублей.

### 2.2. Запрос предложений
При цене от 500 001 рубля проводится запрос коммерческих предложений.
Требуется не менее трёх предложений.
"""


def test_chunker_produces_chunks():
    chunks = chunk_text(SAMPLE, max_chars=400, overlap_chars=80, min_chars=20)
    assert chunks
    assert all(chunk.text.strip() for chunk in chunks)


def test_heading_path_is_hierarchical():
    chunks = chunk_text(SAMPLE, max_chars=400, overlap_chars=0, min_chars=20)
    paths = [chunk.heading_path for chunk in chunks]
    assert any("Регламент" in path and "Раздел 2" in path for path in paths)
    assert any("2.1" in path for path in paths)


def test_ordinals_are_sequential():
    chunks = chunk_text(SAMPLE, max_chars=200, overlap_chars=40, min_chars=20)
    assert [chunk.ord for chunk in chunks] == list(range(len(chunks)))


def test_max_chars_respected_for_long_paragraph():
    long_text = "Пункт. " + " ".join(f"Предложение номер {i}." for i in range(400))
    chunks = chunk_text(long_text, max_chars=500, overlap_chars=0, min_chars=50)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 700 for chunk in chunks)


def test_overlap_adds_previous_context():
    paragraph = " ".join(f"Пункт {i} содержит требование." for i in range(12))
    text = "## Раздел\n\n" + "\n\n".join(paragraph for _ in range(6))
    with_overlap = chunk_text(text, max_chars=400, overlap_chars=150, min_chars=50)
    without_overlap = chunk_text(text, max_chars=400, overlap_chars=0, min_chars=50)
    assert len(with_overlap) == len(without_overlap)
    assert sum(len(c.text) for c in with_overlap) > sum(len(c.text) for c in without_overlap)


def test_overlap_falls_back_to_character_window():
    long_sentence = "Одно очень длинное предложение без точек " * 20
    text = "## Раздел\n\n" + "\n\n".join(long_sentence for _ in range(4))
    chunks = chunk_text(text, max_chars=500, overlap_chars=120, min_chars=50)
    assert len(chunks) > 1
    assert all(chunk.text.strip() for chunk in chunks)


def test_empty_text_returns_nothing():
    assert chunk_text("   \n  ") == []


def test_token_estimate_positive():
    assert estimate_tokens("короткий текст") > 0
