"""Доставка хода агента потоком SSE: события, отказ посреди потока и запись законченного хода."""

from collections.abc import AsyncIterator

from fastapi.sse import ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.core.logging import get_logger
from app.features.leo import errors
from app.features.leo.agent import AgentEvent, AgentOutcome, persist_turn
from app.features.leo.blocks import (
    TextBlock,
)
from app.features.leo.llm import LLMUnavailableError
from app.features.leo.models import Conversation
from app.features.leo.stream import (
    StreamBlock,
    StreamCommand,
    StreamDelta,
    StreamDone,
    StreamPreview,
    StreamStep,
)
from app.shared.enums import Locale

log = get_logger(__name__)


async def refuse(text: str) -> AsyncIterator[ServerSentEvent]:
    """Отказ, доехавший до читателя.

    Поток уже начался, кодом ответа об отказе не сказать — и обрывать его
    молча нельзя: пустой поток выглядит как пропавший ответ. Причина приходит
    обычной репликой и закрывающим `done`, после которого интерфейс снимает
    ожидание.
    """
    yield ServerSentEvent(
        data=StreamBlock(block=TextBlock(text=text)).model_dump(),
        event="block",
    )
    yield ServerSentEvent(data=StreamDone(message_id="").model_dump(), event="done")


def as_sse(event: AgentEvent) -> ServerSentEvent | None:
    """Событие агента в виде события SSE.

    `None` — это итог: он не уходит читателю сам по себе, из него собираются
    блоки ответа и запись реплики.
    """
    if event.kind == "delta":
        return ServerSentEvent(
            data=StreamDelta(text=event.payload["text"]).model_dump(),
            event="delta",
        )
    if event.kind == "preview":
        return ServerSentEvent(
            data=StreamPreview(
                blocks=event.payload["blocks"],
                tail=event.payload["tail"],
            ).model_dump(),
            event="preview",
        )
    if event.kind == "step":
        return ServerSentEvent(
            data=StreamStep(text=event.payload["text"]).model_dump(),
            event="step",
        )
    if event.kind == "command":
        return ServerSentEvent(
            data=StreamCommand.model_validate(event.payload).model_dump(),
            event="command",
        )
    return None


async def pump(
    events: AsyncIterator[AgentEvent],
    conversation: Conversation,
    question: str,
    session: AsyncSession,
    locale: Locale,
) -> AsyncIterator[ServerSentEvent]:
    """Переводит события агента в поток SSE и сохраняет законченный ход.

    Общий для первого хода и для его продолжения после команды: расходиться им
    нельзя, иначе продолжение однажды перестанет сохранять реплику.
    """
    outcome: AgentOutcome | None = None
    try:
        async for event in events:
            message = as_sse(event)
            if message is not None:
                yield message
            elif event.outcome is not None:
                outcome = event.outcome
    except (LLMUnavailableError, DomainError) as exc:
        # Заголовки уже ушли, кодом ответа об ошибке не сказать. Поэтому она
        # доезжает до читателя обычным текстовым блоком, а не обрывом потока.
        log.warning("leo_stream_failed", error=str(exc))
        async for refusal in refuse(errors.reader_message(exc, locale)):
            yield refusal
        return

    if outcome is None:
        # Ход остановлен на команде интерфейсу. Реплику не пишем: она ещё не
        # закончена, а `done` сказал бы читателю, что ответ собран.
        return

    user_message, assistant_message = persist_turn(conversation, question, outcome)
    session.add_all([user_message, assistant_message])
    await session.commit()

    for block in outcome.blocks:
        yield ServerSentEvent(data=StreamBlock(block=block).model_dump(), event="block")

    yield ServerSentEvent(
        data=StreamDone(message_id=str(assistant_message.id)).model_dump(),
        event="done",
    )
