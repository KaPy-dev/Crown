import pytest

from app.adapters.llm import StubLLM
from app.services.generation import extract_citations, snippet_of
from app.services.prompts import build_context, build_user_prompt


def test_valid_citations_are_extracted_in_order():
    used, invalid = extract_citations("Ответ [2] и ещё [1].", max_index=3)
    assert used == [2, 1]
    assert invalid == []


def test_out_of_range_citation_is_flagged():
    used, invalid = extract_citations("Ответ [9].", max_index=3)
    assert used == []
    assert invalid == [9]


def test_duplicate_citations_collapse():
    used, _ = extract_citations("[1] текст [1] снова [1]", max_index=2)
    assert used == [1]


def test_answer_without_citations_is_empty():
    used, invalid = extract_citations("Просто ответ без ссылок", max_index=3)
    assert used == []
    assert invalid == []


def test_snippet_truncates():
    assert snippet_of("а" * 500, limit=100).endswith("...")


def test_context_is_numbered():
    context = build_context(
        [(1, "Регламент", "2.1", "Текст первый"), (2, "Регламент", "2.2", "Текст второй")]
    )
    assert "[1] источник: Регламент → 2.1" in context
    assert "[2] источник: Регламент → 2.2" in context


@pytest.mark.asyncio
async def test_stub_llm_cites_first_fragment():
    context = build_context(
        [(1, "Регламент", "2.1", "Прямая закупка допускается при цене не более 500 000 рублей.")]
    )
    prompt = build_user_prompt("Какой порог?", context)
    result = await StubLLM().complete("system", prompt)
    assert "[1]" in result.text
    assert "500 000" in result.text
