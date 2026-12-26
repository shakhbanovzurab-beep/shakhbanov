"""Чекпоинтер графа: возобновление прерванного хода и уборка старого состояния.

Проверяется против настоящего PostgreSQL и настоящего чекпоинтера LangGraph.
Заменитель в памяти здесь ничего не доказывает: смысл чекпоинта в том, что его
видит другая реплика API, а не та, что его записала.

Записи чекпоинтера идут своим соединением с автокоммитом, поэтому откат
транзакции фикстуры их не трогает. Столкнуться тесты не могут: `thread_id`
выводится из идентификатора диалога, а он у каждого теста свой.
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.commands import CommandOutcome
from app.features.leo.graph.checkpoint import _SERDE, forget, thread_id
from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.runner import resume, run, suspended
from app.features.leo.jobs import stale
from app.features.leo.llm import LLMUnavailableError
from app.features.leo.models import Conversation
from app.features.leo.navigation import build_client_tools
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import RecordingTool, context


class FlakyLLM(ScriptedLLM):
    """Провайдер, который отваливается на заданном ходу.

    Так воспроизводится обрыв посреди задачи: первый ход успел позвать
    инструмент, второй не доехал вовсе.
    """

    def __init__(self, script: list[Any], fail_on: int) -> None:
        super().__init__(script)
        self._fail_on = fail_on
        self.turns = 0

    async def stream(self, messages: list[dict[str, Any]], **kwargs: Any) -> AsyncIterator[Any]:
        """Отдаёт сценарий, но на условленном ходу бросает отказ провайдера."""
        self.turns += 1
        if self.turns == self._fail_on:
            raise LLMUnavailableError("провайдер лёг")
        async for chunk in super().stream(messages, **kwargs):
            yield chunk


async def _create_checkpoint_schema(dsn: str) -> None:
    """Разворачивает таблицы чекпоинтера."""
    async with AsyncPostgresSaver.from_conn_string(dsn) as checkpointer:
        await checkpointer.setup()


@pytest.fixture(scope="session")
def checkpoint_dsn(postgres_dsn: str) -> str:
    """Строка подключения чекпоинтера; схема развёрнута один раз на сессию.

    Развернуть её внутри теста нельзя: `setup()` строит индексы CONCURRENTLY,
    а такой индекс ждёт завершения всех транзакций, открытых раньше него.
    Фикстура `session` держит свою транзакцию открытой до конца теста — и
    ожидание не кончилось бы никогда.
    """
    dsn = postgres_dsn.replace("postgresql+asyncpg://", "postgresql://")
    asyncio.run(_create_checkpoint_schema(dsn))
    return dsn


@pytest.fixture
async def saver(checkpoint_dsn: str) -> AsyncIterator[AsyncPostgresSaver]:
    """Настоящий чекпоинтер на поднятом для тестов PostgreSQL."""
    # Сериализатор тот же, что у приложения: на нём и проверяется, что наши
    # типы переживают запись и чтение чекпоинта.
    async with AsyncPostgresSaver.from_conn_string(
        checkpoint_dsn,
        serde=_SERDE,
    ) as checkpointer:
        yield checkpointer


@pytest.fixture
async def conversation(session: AsyncSession) -> Conversation:
    """Пустой диалог гостя."""
    row = Conversation(anonymous_id="guest-checkpoint", locale=Locale.RU)
    session.add(row)
    await session.commit()
    await session.refresh(row, ["messages"])
    return row


def config_of(conversation: Conversation) -> dict[str, Any]:
    """Конфигурация обращения к чекпоинтеру для этого диалога."""
    return {"configurable": {"thread_id": thread_id(conversation)}}


async def drain(events: AsyncIterator[AgentEvent]) -> list[AgentEvent]:
    """Собирает поток событий в список."""
    return [event async for event in events]


# --- Идентификатор потока ---


def test_thread_id_is_stable() -> None:
    row = Conversation(id=uuid4(), anonymous_id="guest", locale=Locale.RU)

    assert thread_id(row) == thread_id(row)


def test_thread_id_depends_on_the_owner() -> None:
    """Один и тот же диалог у разных владельцев — разные потоки.

    Владение проверяется до агента, но ключ потока не должен выводиться из
    одного лишь того, что приходит снаружи.
    """
    shared = uuid4()
    guest = Conversation(id=shared, anonymous_id="guest", locale=Locale.RU)
    account = Conversation(id=shared, user_id=uuid4(), locale=Locale.RU)

    assert thread_id(guest) != thread_id(account)


def test_thread_id_does_not_leak_the_conversation_id() -> None:
    row = Conversation(id=uuid4(), anonymous_id="guest", locale=Locale.RU)

    assert str(row.id) not in thread_id(row)


# --- Возобновление ---


async def test_interrupted_run_resumes_without_repeating_side_effects(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    """Обрыв посреди хода не заставляет звать инструмент заново."""
    tool = RecordingTool()
    llm = FlakyLLM([wants("search_blog", {"query": "STL"}), answer("Готово")], fail_on=2)
    toolbox = {"search_blog": tool}

    with pytest.raises(LLMUnavailableError):
        await drain(
            run(
                conversation,
                "Вопрос",
                context(session, conversation, llm=llm, toolbox=toolbox),
                saver,
            ),
        )

    assert len(tool.calls) == 1

    events = await drain(
        run(
            conversation,
            "Вопрос",
            context(session, conversation, llm=llm, toolbox=toolbox),
            saver,
        ),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.answer == "Готово"
    # Инструмент позвали ровно один раз за оба прогона: побочное действие
    # уже выполненного шага при возобновлении не повторяется.
    assert len(tool.calls) == 1
    # И его результат никуда не делся — трасса пережила обрыв.
    assert [step.tool for step in outcome.trace] == ["search_blog"]


async def test_a_new_question_starts_a_fresh_run(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    """Новый вопрос не доигрывает брошенный ход предыдущего."""
    tool = RecordingTool()
    broken = FlakyLLM([wants("search_blog", {"query": "STL"})], fail_on=2)
    toolbox = {"search_blog": tool}

    with pytest.raises(LLMUnavailableError):
        await drain(
            run(
                conversation,
                "Первый вопрос",
                context(session, conversation, llm=broken, toolbox=toolbox),
                saver,
            ),
        )

    events = await drain(
        run(
            conversation,
            "Совсем другой вопрос",
            context(
                session,
                conversation,
                llm=ScriptedLLM([answer("Другой ответ")]),
                toolbox=toolbox,
            ),
            saver,
        ),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.answer == "Другой ответ"
    # Ход начат с нуля: следов чужого поиска в нём нет.
    assert outcome.trace == []


async def test_finished_run_does_not_resume(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    """Законченный ход не доигрывается: тот же вопрос спрашивают заново."""
    toolbox: dict[str, Any] = {}
    first = await drain(
        run(
            conversation,
            "Вопрос",
            context(session, conversation, llm=ScriptedLLM([answer("Раз")]), toolbox=toolbox),
            saver,
        ),
    )
    second = await drain(
        run(
            conversation,
            "Вопрос",
            context(session, conversation, llm=ScriptedLLM([answer("Два")]), toolbox=toolbox),
            saver,
        ),
    )

    assert first[-1].outcome is not None
    assert second[-1].outcome is not None
    assert first[-1].outcome.answer == "Раз"
    assert second[-1].outcome.answer == "Два"


# --- Уборка ---


async def test_forget_drops_the_saved_run(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
    postgres_dsn: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `forget` открывает своё соединение по настройке приложения — направляем
    # её на ту же базу, где стоит чекпоинтер теста.
    monkeypatch.setattr(settings, "postgres_dsn", postgres_dsn)

    await drain(
        run(
            conversation,
            "Вопрос",
            context(session, conversation, llm=ScriptedLLM([answer("Ответ")])),
            saver,
        ),
    )
    assert await saver.aget_tuple(config_of(conversation)) is not None

    removed = await forget([conversation])

    assert removed == 1
    assert await saver.aget_tuple(config_of(conversation)) is None


async def test_forget_on_empty_list_touches_nothing() -> None:
    assert await forget([]) == 0


async def test_stale_selects_only_untouched_conversations(session: AsyncSession) -> None:
    old = Conversation(anonymous_id="old", locale=Locale.RU)
    recent = Conversation(anonymous_id="recent", locale=Locale.RU)
    session.add_all([old, recent])
    await session.commit()

    old.updated_at = datetime.now(UTC) - timedelta(days=90)
    await session.commit()

    found = await stale(session, datetime.now(UTC) - timedelta(days=30))

    assert [row.anonymous_id for row in found] == ["old"]


# --- Команда интерфейсу ---------------------------------------------------


async def test_command_stops_the_run_until_the_receipt_arrives(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    """Команда останавливает ход. Без квитанции ответа не будет."""
    llm = ScriptedLLM([wants("navigate", {"route": "/lab"}), answer("Открыл лабораторию")])
    clients = build_client_tools(Locale.RU)

    first = await drain(
        run(
            conversation,
            "Открой лабораторию",
            context(session, conversation, llm=llm, client_tools=clients),
            saver,
        ),
    )

    commands = [event for event in first if event.kind == "command"]
    assert len(commands) == 1
    assert commands[0].payload["command"] == {"type": "navigate", "route": "/lab"}
    # Ход не закончен: итога нет, и сохранять реплику нечего.
    assert all(event.outcome is None for event in first)

    waiting = await suspended(conversation, saver)
    assert waiting is not None
    assert waiting.command.call_id == commands[0].payload["call_id"]
    assert waiting.question == "Открой лабораторию"

    events = await drain(
        resume(
            conversation,
            CommandOutcome(ok=True, note="перешёл на /lab"),
            context(session, conversation, llm=llm, client_tools=clients),
            saver,
        ),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.answer == "Открыл лабораторию"
    # Исход команды лёг в трассу — читателю видно, что именно было сделано.
    assert [step.tool for step in outcome.trace] == ["navigate"]
    assert "перешёл на /lab" in outcome.trace[0].label


async def test_failed_command_is_reported_as_failed(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    """Агент не вправе назвать выполненным то, что интерфейс не выполнил."""
    llm = ScriptedLLM([wants("focus_block", {"block_id": "b1"}), answer("Не вышло")])
    clients = build_client_tools(Locale.RU)

    await drain(
        run(
            conversation,
            "Покажи блок",
            context(session, conversation, llm=llm, client_tools=clients),
            saver,
        ),
    )
    events = await drain(
        resume(
            conversation,
            CommandOutcome(ok=False, note="этого блока на странице уже нет"),
            context(session, conversation, llm=llm, client_tools=clients),
            saver,
        ),
    )

    outcome = events[-1].outcome
    assert outcome is not None
    assert outcome.trace[0].is_error is True


async def test_nothing_is_awaited_on_a_finished_run(
    session: AsyncSession,
    conversation: Conversation,
    saver: AsyncPostgresSaver,
) -> None:
    await drain(
        run(
            conversation,
            "Вопрос",
            context(session, conversation, llm=ScriptedLLM([answer("Ответ")])),
            saver,
        ),
    )

    assert await suspended(conversation, saver) is None
