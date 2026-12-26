"""Агент Leo: цикл вызовов, источники и системная подсказка."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.agent import LeoAgent
from app.features.leo.models import Conversation, Message
from app.models import User
from app.shared.enums import Locale
from tests.conftest import make_post
from tests.leo_fakes import ScriptedLLM, answer, wants


async def test_agent_returns_direct_answer(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([answer("Автор блога — Зураб Шахбанов.")])
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Кто автор блога?")

    assert outcome.answer == "Автор блога — Зураб Шахбанов."
    assert outcome.trace == []
    assert outcome.prompt_tokens == 100


async def test_agent_calls_tool_then_answers(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="p-value", title_ru="p-value не то, что вы думаете")
    llm = ScriptedLLM(
        [
            wants("search_blog", {"query": "p-value"}),
            answer("Короткий разбор в материале про p-value."),
        ],
    )
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Что почитать про p-value?")

    assert outcome.answer.startswith("Короткий разбор")
    assert len(outcome.trace) == 1
    assert outcome.trace[0].tool == "search_blog"
    assert [c.slug for c in outcome.citations] == ["p-value"]


async def test_agent_accumulates_tokens_across_steps(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="stl", title_ru="Сезонность")
    llm = ScriptedLLM([wants("search_blog", {"query": "STL"}), answer("Ответ.")])
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Расскажи про STL")

    assert outcome.prompt_tokens == 180
    assert outcome.completion_tokens == 70


async def test_agent_survives_unknown_tool(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    llm = ScriptedLLM([wants("выдуманный_инструмент", {}), answer("Всё равно отвечу.")])
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Вопрос")

    assert outcome.answer == "Всё равно отвечу."
    assert outcome.trace[0].is_error


async def test_agent_stops_at_iteration_cap(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    """Зациклившаяся модель не должна тратить бюджет бесконечно.

    Потолок ходов здесь даже не понадобится: модель просит один и тот же вызов
    с теми же аргументами, и это ловится раньше — вторым заходом. Второй раз он
    вернул бы тот же результат, поэтому продолжать незачем.
    """
    await make_post(session, author, slug="loop", title_ru="Цикл")
    llm = ScriptedLLM([wants("search_blog", {"query": "цикл"}) for _ in range(50)])
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Вопрос")

    assert len(llm.calls) < settings.leo_max_tool_iterations
    assert "повторяется" in outcome.answer


async def test_agent_deduplicates_citations(
    session: AsyncSession,
    author: User,
    conversation: Conversation,
) -> None:
    await make_post(session, author, slug="once", title_ru="Однажды")
    llm = ScriptedLLM(
        [
            wants("search_blog", {"query": "Однажды"}),
            wants("read_article", {"slug": "once"}),
            answer("Ответ."),
        ],
    )
    agent = LeoAgent(session, llm=llm, locale=Locale.RU)

    outcome = await agent.answer(conversation, "Вопрос")

    assert [c.slug for c in outcome.citations] == ["once"]


async def test_system_prompt_forbids_inventing_content(session: AsyncSession) -> None:
    """Промпт запрещает выдавать собственные знания за содержание блога."""
    prompt = await LeoAgent(session, locale=Locale.RU).system_prompt()

    assert "не выдавай свой ответ за содержание блога" in prompt
    assert "не додумывай" in prompt


async def test_system_prompt_separates_general_questions_from_blog_ones(
    session: AsyncSession,
) -> None:
    """Общий вопрос не должен тянуть за собой поиск по блогу и отказ отвечать."""
    prompt = await LeoAgent(session, locale=Locale.RU).system_prompt()

    assert "Не вызывай search_blog" in prompt
    assert "Не отказывайся отвечать" in prompt


async def test_english_prompt_is_used_for_english_locale(session: AsyncSession) -> None:
    prompt = await LeoAgent(session, locale=Locale.EN).system_prompt()

    assert "You are Leo" in prompt


async def test_agent_passes_history_to_model(
    session: AsyncSession,
    conversation: Conversation,
) -> None:
    session.add_all(
        [
            Message(conversation_id=conversation.id, role="user", content="Первый вопрос"),
            Message(conversation_id=conversation.id, role="assistant", content="Первый ответ"),
        ],
    )
    await session.commit()
    await session.refresh(conversation, ["messages"])

    llm = ScriptedLLM([answer("Второй ответ.")])
    await LeoAgent(session, llm=llm, locale=Locale.RU).answer(conversation, "Второй вопрос")

    contents = [m["content"] for m in llm.calls[0]]
    assert "Первый вопрос" in contents
    assert "Первый ответ" in contents
