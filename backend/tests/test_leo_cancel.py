"""Отмена: читатель нажал «Стоп».

§11 требует отмены сквозной, а §15.8 делает её критерием приёмки: счёт
прекращается, панель показывает «остановлено», следующая реплика продолжает
диалог без потери контекста.

Главное здесь — что отмена это **исход, а не сбой**. Ход оборвался посреди
работы, но всё, что агент успел сделать в блокноте читателя, уже произошло:
код записан, ячейка запущена. Молча снять поток значило бы оставить читателя с
изменённым блокнотом и без единой строчки о том, откуда это взялось. Поэтому
отмена пишется репликой и журналом действий — ровно как законченный ход.

Отдельным запросом, а не обрывом соединения: обрыв ничего не гарантирует —
вкладку могли закрыть, сеть могла моргнуть, — а читателю нужно, чтобы работа
именно прекратилась.
"""

import logging

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.agent import cancelled, persist_turn
from app.features.leo.commands import CommandOutcome
from app.features.leo.graph.limits import explain
from app.features.leo.graph.runner import discard, resume, run, snapshot, suspended
from app.features.leo.hands import build_hand_tools
from app.features.leo.models import AgentAction, Conversation, Message
from app.features.leo.navigation import build_client_tools
from app.shared.enums import Locale
from tests.leo_fakes import ScriptedLLM, answer, wants
from tests.leo_harness import context, conversation  # noqa: F401
from tests.test_leo_checkpoint import checkpoint_dsn, drain, saver  # noqa: F401
from tests.test_leo_perception import page

CLIENTS = build_client_tools(Locale.RU)


async def started(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
    question: str = "Открой лабораторию",
) -> None:
    """Начинает ход и оставляет его стоять на команде интерфейсу."""
    llm = ScriptedLLM([wants("navigate", {"route": "/lab"}), answer("Открыл лабораторию")])
    await drain(
        run(
            conversation,
            question,
            context(session, conversation, llm=llm, client_tools=CLIENTS),
            saver,  # type: ignore[arg-type]
        ),
    )


# --- Состояние оборванного хода ---


async def test_a_suspended_turn_keeps_what_it_did(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Состояние прерванного хода читается целиком: вопрос, трасса, действия."""
    await started(session, conversation, saver)

    state = await snapshot(conversation, saver)  # type: ignore[arg-type]

    assert state is not None
    assert state.question == "Открой лабораторию"


async def test_a_thread_that_never_ran_has_no_state(
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Останавливать нечего — не ошибка."""
    assert await snapshot(conversation, saver) is None  # type: ignore[arg-type]


async def test_discard_removes_the_unfinished_turn(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Снятый поток больше ничего не ждёт.

    Оставить прерывание значило бы хранить вопрос, которого читатель уже не
    задаёт, и однажды доиграть команду, отменённую полчаса назад.
    """
    await started(session, conversation, saver)
    assert await suspended(conversation, saver) is not None  # type: ignore[arg-type]

    await discard(conversation, saver)  # type: ignore[arg-type]

    assert await suspended(conversation, saver) is None  # type: ignore[arg-type]
    assert await snapshot(conversation, saver) is None  # type: ignore[arg-type]


# --- Отмена как исход ---


async def test_cancelling_names_itself_to_the_reader(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Отмена объясняется словами, а не оборванным ответом."""
    await started(session, conversation, saver)
    stopped = await cancelled(conversation, saver)  # type: ignore[arg-type]

    assert stopped is not None
    question, outcome = stopped
    assert question == "Открой лабораторию"
    assert outcome.stop_reason == "cancelled"
    assert explain("cancelled", Locale.RU) in outcome.answer


async def test_cancelling_is_not_a_failure(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Отмена — законный исход: читатель вправе передумать."""
    await started(session, conversation, saver)
    stopped = await cancelled(conversation, saver)  # type: ignore[arg-type]

    assert stopped is not None
    assert "Остановился" in stopped[1].answer


async def test_cancelling_an_idle_dialogue_stops_nothing(
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Читатель мог нажать «Стоп» ровно тогда, когда ход и сам договорил."""
    assert await cancelled(conversation, saver) is None  # type: ignore[arg-type]


async def test_cancelling_leaves_the_thread_clean(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """После отмены поток ничего не ждёт: следующий вопрос начинается заново."""
    await started(session, conversation, saver)
    await cancelled(conversation, saver)  # type: ignore[arg-type]

    assert await suspended(conversation, saver) is None  # type: ignore[arg-type]


# --- Состояние переживает чекпоинт целиком ---


async def test_the_page_snapshot_survives_the_checkpoint(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Прочитанный чекпоинт возвращает снимок страницы, а не пустоту.

    Список разрешённых типов сериализатор сверяет парой «модуль, имя». Пока в
    нём стоял один модуль, он не совпадал ни с чем, и всё своё — снимок
    страницы, трасса, план — молча блокировалось на чтении. Возобновление
    прерванного хода при этом теряло страницу, на которой ход начинался.
    """
    llm = ScriptedLLM(
        [answer("Вписать решение"), wants("write_code", {"block_id": "b1", "code": "SELECT 1"})],
    )
    with caplog.at_level(logging.WARNING):
        await drain(
            run(
                conversation,
                "Впиши решение",
                context(
                    session,
                    conversation,
                    llm=llm,
                    client_tools={**CLIENTS, **build_hand_tools(Locale.RU)},
                ),
                saver,  # type: ignore[arg-type]
                page(),
            ),
        )
        state = await snapshot(conversation, saver)  # type: ignore[arg-type]

    assert state is not None
    assert state.page is not None
    assert [block.id for block in state.page.blocks] == [block.id for block in page().blocks]
    assert "Blocked deserialization" not in caplog.text


# --- Журнал не теряет отменённое ---


async def test_what_was_done_before_the_stop_is_written_down(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Действия, совершённые до «Стоп», попадают в журнал.

    Это и есть смысл отмены как исхода: код в блокноте читателя уже изменён, и
    аудит обязан объяснить, откуда он там взялся. Ход здесь останавливают на
    второй команде — то есть после того, как первая была выполнена и о ней
    приехала квитанция.
    """
    # Первый ход модели съедает `plan`: на странице есть блоки, и план
    # спрашивается до того, как агент возьмётся за инструменты.
    llm = ScriptedLLM(
        [
            answer("Вписать решение\nЗапустить"),
            wants("write_code", {"block_id": "b1", "code": "SELECT 1"}),
            wants("run_block", {"block_id": "b1"}),
            answer("Готово"),
        ],
    )
    tools = {**CLIENTS, **build_hand_tools(Locale.RU)}

    await drain(
        run(
            conversation,
            "Впиши решение",
            context(session, conversation, llm=llm, client_tools=tools),
            saver,  # type: ignore[arg-type]
            page(),
        ),
    )
    await drain(
        resume(
            conversation,
            CommandOutcome(ok=True, note="Код записан.", code="SELECT 1"),
            context(session, conversation, llm=llm, client_tools=tools),
            saver,  # type: ignore[arg-type]
        ),
    )

    stopped = await cancelled(conversation, saver)  # type: ignore[arg-type]
    assert stopped is not None

    question, outcome = stopped
    user_message, assistant_message = persist_turn(conversation, question, outcome)
    session.add_all([user_message, assistant_message])
    await session.flush()

    written = (
        (
            await session.execute(
                select(AgentAction).where(AgentAction.conversation_id == conversation.id),
            )
        )
        .scalars()
        .all()
    )

    assert [item.action for item in written] == ["write_code"]
    assert written[0].after == "SELECT 1"


async def test_a_cancelled_turn_is_a_reply_like_any_other(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
    saver: object,  # noqa: F811
) -> None:
    """Реплика записывается парой «вопрос — ответ», как у законченного хода.

    Иначе следующая реплика читателя пришлась бы на диалог, в котором его
    вопрос не задан, а ответ взялся ниоткуда.
    """
    await started(session, conversation, saver)
    stopped = await cancelled(conversation, saver)  # type: ignore[arg-type]
    assert stopped is not None

    user_message, assistant_message = persist_turn(conversation, *stopped)
    session.add_all([user_message, assistant_message])
    await session.flush()

    rows = (
        (
            await session.execute(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at),
            )
        )
        .scalars()
        .all()
    )

    assert [row.role for row in rows] == ["user", "assistant"]
    assert rows[0].content == "Открой лабораторию"
