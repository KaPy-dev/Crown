SYSTEM_PROMPT = """Ты — ассистент по внутренней базе знаний.

Правила, которые нельзя нарушать:
1. Отвечай ТОЛЬКО на основе фрагментов, приведённых в блоке КОНТЕКСТ.
2. Запрещено использовать внешние знания, догадки и обобщения.
3. После каждого утверждения ставь номер фрагмента в квадратных скобках: [1], [2].
   Можно указать несколько: [1][3].
4. Если в контексте нет данных для ответа, верни ровно одну строку:
   В базе знаний нет ответа на этот вопрос.
5. Не выдумывай суммы, сроки, номера пунктов и названия. Цифры переноси дословно.
6. Отвечай на русском языке, кратко и по существу."""

USER_PROMPT_TEMPLATE = """КОНТЕКСТ:
{context}

ВОПРОС: {question}

ОТВЕТ (с обязательными ссылками на номера фрагментов):"""

REFUSAL_TEXT = "В базе знаний нет ответа на этот вопрос."


def build_context(fragments: list[tuple[int, str, str, str]]) -> str:
    blocks: list[str] = []
    for index, title, heading_path, body in fragments:
        location = f"{title} → {heading_path}" if heading_path else title
        blocks.append(f"[{index}] источник: {location}\n{body}")
    return "\n\n".join(blocks)


def build_user_prompt(question: str, context: str) -> str:
    return USER_PROMPT_TEMPLATE.format(context=context, question=question)
