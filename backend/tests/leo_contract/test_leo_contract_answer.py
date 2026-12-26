"""Контракт сообщений Leo: ответ агента списком блоков."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.agent import LeoAgent
from app.features.leo.models import Conversation
from app.features.leo.schemas import AskRequest
from app.features.leo.service import LeoService, Viewer
from app.models import User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.leo_fakes import ScriptedLLM, answer, wants


async def test_answer_is_returned_as_blocks(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="p-value", title_ru="p-value не то, что вы думаете")
    llm = ScriptedLLM([wants("search_blog", {"query": "p-value"}), answer("Короткий разбор.")])

    outcome = await LeoAgent(session, llm=llm, locale=Locale.RU).answer(
        conversation,
        "Что почитать про p-value?",
    )

    kinds = [block.type for block in outcome.blocks]
    assert kinds == ["tool", "text", "cite"]


async def test_tool_block_precedes_text(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """След инструмента объясняет, на чём основан ответ, — он идёт первым."""
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM([wants("search_blog", {"query": "STL"}), answer("Ответ.")])

    blocks = (
        await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Вопрос")
    ).blocks

    assert blocks[0].type == "tool"
    assert blocks[0].tool == "search_blog"


async def test_failed_tool_is_marked_in_block(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([wants("выдуманный", {}), answer("Всё равно отвечу.")])

    blocks = (
        await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Вопрос")
    ).blocks

    assert blocks[0].status == "error"


async def test_rich_answer_is_split_into_blocks(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """Модель отдаёт один markdown; читатель видит код, формулу и цитату."""
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM(
        [
            wants("search_blog", {"query": "Сезонность"}),
            answer(
                "Разложение считается так.\n\n"
                "$$y(t) = T(t) + S(t)$$\n\n"
                "```python STL-разложение\nres = STL(s, period=12).fit()\n```\n\n"
                "> Сезонность не шум.\n> — Зураб Шахбанов",
            ),
        ],
    )

    blocks = (
        await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Как считать STL?")
    ).blocks

    assert [block.type for block in blocks] == [
        "tool",
        "text",
        "math",
        "code",
        "quote",
        "cite",
    ]


async def test_generated_python_block_offers_a_run_button(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    """Кнопка запуска появляется у тех языков, что заявлены исполняемыми."""
    llm = ScriptedLLM([answer("```python\nprint(1)\n```\n\n```bash\nls\n```")])

    blocks = (
        await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Покажи код")
    ).blocks

    assert [block.runnable for block in blocks] == [True, False]


async def test_answer_without_markup_is_still_one_text_block(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Просто ответ без разметки.")])

    blocks = (
        await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Вопрос")
    ).blocks

    assert [block.type for block in blocks] == ["text"]


async def test_blocks_are_persisted_with_message(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="saved", title_ru="Сохранённый")
    llm = ScriptedLLM([wants("search_blog", {"query": "Сохранённый"}), answer("Готово.")])

    _, message = await LeoService(session, llm).ask(
        AskRequest(question="Вопрос", conversation_id=conversation.id),
        Locale.RU,
        Viewer(anonymous_id="guest-contract"),
    )

    assert message.blocks is not None
    assert [b["type"] for b in message.blocks] == ["tool", "text", "cite"]
