"""Контракт сообщений Leo: поток."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.agent import LeoAgent
from app.features.leo.blog_tools import SearchBlogTool, build_toolbox
from app.features.leo.models import Conversation
from app.features.leo.tools import tool_schemas
from app.models import User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.leo_fakes import ScriptedLLM, answer, wants


async def test_stream_sends_text_before_the_outcome(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Читатель видит ответ с первых токенов, а не после того, как он собран."""
    llm = ScriptedLLM([answer("Ответ из нескольких слов.")])

    kinds = [
        event.kind
        async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(
            conversation,
            "Вопрос",
        )
    ]

    assert kinds[0] == "delta"
    assert kinds[-1] == "outcome"
    assert kinds.count("delta") > 1


async def test_stream_reassembles_the_answer_from_chunks(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Ответ из нескольких слов.")])
    deltas: list[str] = []
    outcome = None

    async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(conversation, "Вопрос"):
        if event.kind == "delta":
            deltas.append(event.payload["text"])
        elif event.outcome is not None:
            outcome = event.outcome

    assert outcome is not None
    assert "".join(deltas) == outcome.answer


async def test_stream_announces_the_tool_before_running_it(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """Строка «Ищу по блогу» объясняет паузу, поэтому идёт до вызова."""
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM([wants("search_blog", {"query": "Сезонность"}), answer("Готово.")])

    steps = [
        event.payload["text"]
        async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(
            conversation,
            "Вопрос",
        )
        if event.kind == "step"
    ]

    assert steps[0] == SearchBlogTool.running_label(Locale.RU)
    assert "«Сезонность»" in steps[1]


async def test_tool_arguments_are_echoed_back_to_the_model(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """Без аргументов следующий ход теряет контекст собственного вызова."""
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM([wants("search_blog", {"query": "Сезонность"}), answer("Готово.")])

    await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Вопрос")

    echoed = [m for m in llm.calls[-1] if m.get("role") == "assistant" and m.get("tool_calls")]
    assert "Сезонность" in echoed[0]["tool_calls"][0]["function"]["arguments"]


async def test_answer_without_tools_makes_a_single_model_call(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Общий вопрос не должен тянуть за собой поиск по блогу."""
    llm = ScriptedLLM([answer("```python\nprint(1)\n```")])

    outcome = await LeoAgent(session, llm=llm, locale=Locale.RU).answer(
        conversation,
        "Напиши код на Python",
    )

    assert len(llm.calls) == 1
    assert outcome.trace == []
    assert [block.type for block in outcome.blocks] == ["code"]


async def test_stream_shows_finished_blocks_before_the_answer_ends(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Дописанный блок кода виден до того, как модель договорит."""
    llm = ScriptedLLM([answer("Пример.\n\n```python\nprint(1)\n```\n\nГотово.")])

    previews = [
        [block.type for block in event.payload["blocks"]]
        async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(
            conversation,
            "Вопрос",
        )
        if event.kind == "preview"
    ]

    assert ["text", "code"] in previews


async def test_preview_tail_is_the_part_still_being_written(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Хвост показывается текстом, пока не станет блоком."""
    llm = ScriptedLLM([answer("Пример.\n\n```python\nprint(1)\n```")])

    tails = [
        event.payload["tail"]
        async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(
            conversation,
            "Вопрос",
        )
        if event.kind == "preview"
    ]

    assert any(tail.startswith("```python") for tail in tails)


async def test_preview_is_not_sent_when_nothing_new_is_finished(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Растущий абзац не шлёт превью на каждой строке: блоков в нём не прибыло."""
    llm = ScriptedLLM([answer("Одна мысль без разметки.")])

    previews = [
        event
        async for event in LeoAgent(session, llm=llm, locale=Locale.RU).stream(
            conversation,
            "Вопрос",
        )
        if event.kind == "preview"
    ]

    assert previews == []


async def test_first_turn_offers_only_tools_usable_right_away(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Инструменты со слагом бесполезны до поиска — и стоят времени на раздумье."""
    schemas = tool_schemas(build_toolbox(Locale.RU, None), after_lookup=False)

    names = {schema["function"]["name"] for schema in schemas}
    assert "search_blog" in names
    assert "read_article" not in names
    assert "list_series" not in names


async def test_every_tool_returns_after_a_lookup(session: AsyncSession) -> None:
    schemas = tool_schemas(build_toolbox(Locale.RU, None), after_lookup=True)

    assert len(schemas) == 4
