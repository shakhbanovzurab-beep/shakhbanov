"""Эндпоинты агента Leo.

Пути и формат ответов соответствуют контракту сообщений Leo. Отличие одно:
сохранён префикс
версии /api/v1, общий для всего API, — в спецификации он опущен.
"""

from collections.abc import AsyncIterable
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Response, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import TypeAdapter

from app.core.db import session_factory
from app.core.deps import RedisDep, SessionDep
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.core.ratelimit import LeoRateLimit, WriteRateLimit
from app.features.lab.identity import IdentityDep
from app.features.lab.schemas import ExecuteRequest
from app.features.leo import errors
from app.features.leo.agent import LeoAgent, persist_turn
from app.features.leo.blocks import (
    Block,
    MessageResponse,
    RunRequest,
    RunResponse,
    TextBlock,
    ThreadSummary,
)
from app.features.leo.blocks import FeedbackRequest as BlockFeedback
from app.features.leo.delivery import pump, refuse
from app.features.leo.deps import (
    AskDep,
    KnownViewerDep,
    LabServiceDep,
    ServiceDep,
    ViewerDep,
    ensure_guest_identity,
)
from app.features.leo.models import Message
from app.features.leo.moods import MoodService
from app.features.leo.run_view import as_run_response
from app.features.leo.schemas import (
    CancelRequest,
    CancelResponse,
    ConversationRead,
    MoodResponse,
    ResumeRequest,
)
from app.features.leo.stream import (
    StreamBlock,
    StreamDone,
)
from app.shared.context import ContextDep

log = get_logger(__name__)

# Набор данных для SQL-блоков чата. Блок в разговоре не выбирает базу, а
# исполниться должен: учебный кинопрокат — то, о чём Leo и рассказывает.
LEO_SQL_DATASET: Final = "dvdrental"

router = APIRouter(prefix="/leo", tags=["leo"])


def _blocks_of(message: Message) -> list[Block]:
    """Разбирает блоки, сохранённые в JSONB, обратно в модели контракта."""
    adapter: TypeAdapter[list[Block]] = TypeAdapter(list[Block])
    return adapter.validate_python(message.blocks or [])


@router.post("/messages", summary="Задать вопрос Leo", dependencies=[LeoRateLimit])
async def create_message(
    payload: AskDep,
    service: ServiceDep,
    ctx: ContextDep,
    known: KnownViewerDep,
) -> MessageResponse:
    """Возвращает готовый ответ списком блоков.

    Для гостей действует дневной лимит вопросов: без него диалог с моделью
    становится открытым способом расходовать бюджет на токены.
    """
    try:
        conversation, message = await service.ask(payload, ctx.locale, known)
    except DomainError as exc:
        raise errors.for_reader(exc, ctx.locale) from exc
    return MessageResponse(
        message_id=str(message.id),
        conversation_id=str(conversation.id),
        blocks=_blocks_of(message),
    )


@router.post(
    "/stream",
    response_class=EventSourceResponse,
    summary="Ответ Leo потоком",
    dependencies=[LeoRateLimit],
)
async def stream_message(
    payload: AskDep,
    service: ServiceDep,
    session: SessionDep,
    ctx: ContextDep,
    known: KnownViewerDep,
) -> AsyncIterable[ServerSentEvent]:
    """Отдаёт текст ответа по мере генерации, затем готовые блоки.

    События идут в порядке `conversation` → (`step` | `delta` | `preview`)* →
    `block`* → `done`. `delta` уходит с первых токенов, поэтому ответ виден
    сразу; `preview` приносит уже дописанные блоки, и код с формулами
    оформляются ещё до конца ответа; `block` в конце дают окончательный набор.

    Дневной лимит вопросов проверяется внутри `start_or_resume` — то есть и
    здесь тоже. Раньше проверка жила в `ask()`, которого этот маршрут не
    вызывает, и потоковый эндпоинт не считал вопросы вовсе.
    """
    try:
        conversation = await service.start_or_resume(payload, ctx.locale, known)
    except DomainError as exc:
        # Заголовки потока уже ушли, и кодом ответа об отказе не сказать.
        # Молчать нельзя: пустой поток читатель видит как пропавший ответ —
        # вопрос отправлен, кружок крутится, и ничего не происходит. Отказ
        # доезжает репликой, как и недоступность модели ниже.
        log.warning("leo_stream_refused", code=exc.code, error=exc.message)
        async for refusal in refuse(errors.reader_message(exc, ctx.locale)):
            yield refusal
        return
    agent = LeoAgent(
        session,
        locale=ctx.locale,
        user_id=known.user_id,
        sessions=session_factory,
        interactive=True,
    )

    yield ServerSentEvent(
        data={"conversation_id": str(conversation.id)},
        event="conversation",
    )

    async for event in pump(
        agent.stream(conversation, payload.question, payload.page),
        conversation,
        payload.question,
        session,
        ctx.locale,
    ):
        yield event


@router.post(
    "/resume",
    response_class=EventSourceResponse,
    summary="Квитанция о выполненной команде",
    dependencies=[LeoRateLimit],
)
async def resume_command(
    payload: ResumeRequest,
    service: ServiceDep,
    session: SessionDep,
    ctx: ContextDep,
    viewer: ViewerDep,
) -> AsyncIterable[ServerSentEvent]:
    """Продолжает ход, остановленный на команде интерфейсу.

    Квитанция сверяется с тем, чего ход действительно ждёт: продолжить можно
    только заданную команду и только один раз. Повторная отправка той же
    квитанции — обычное дело при перезагрузке вкладки, и она не должна
    доигрывать ход второй раз.
    """
    conversation = await service.get_conversation(payload.conversation_id, viewer, ctx.locale)
    agent = LeoAgent(
        session,
        locale=ctx.locale,
        user_id=viewer.user_id,
        sessions=session_factory,
        interactive=True,
    )

    waiting = await agent.awaiting(conversation)
    if waiting is None or waiting.command.call_id != payload.call_id:
        log.info("leo_resume_stale", conversation=str(conversation.id), call=payload.call_id)
        yield ServerSentEvent(
            data=StreamBlock(block=TextBlock(text=errors.STALE_RESUME(ctx.locale))).model_dump(),
            event="block",
        )
        yield ServerSentEvent(data=StreamDone(message_id="").model_dump(), event="done")
        return

    async for event in pump(
        agent.continue_after(conversation, payload.outcome),
        conversation,
        waiting.question,
        session,
        ctx.locale,
    ):
        yield event


@router.post("/cancel", summary="Остановить начатый ход", dependencies=[LeoRateLimit])
async def cancel_turn(
    payload: CancelRequest,
    service: ServiceDep,
    session: SessionDep,
    ctx: ContextDep,
    viewer: ViewerDep,
) -> CancelResponse:
    """Останавливает работу агента по просьбе читателя.

    Отмена — законный исход, а не сбой, и потому она записывается репликой:
    всё, что агент успел сделать в блокноте, уже произошло, и в журнале это
    обязано остаться. Молча снятый поток оставил бы читателя с изменённым
    кодом и без единой строчки о том, откуда он взялся.

    Останавливать нечего — не ошибка: читатель мог нажать «Стоп» ровно тогда,
    когда ход и сам дошёл до ответа.
    """
    conversation = await service.get_conversation(payload.conversation_id, viewer, ctx.locale)
    agent = LeoAgent(session, locale=ctx.locale, user_id=viewer.user_id, interactive=True)

    stopped = await agent.cancel(conversation)
    if stopped is None:
        return CancelResponse()

    question, outcome = stopped
    user_message, assistant_message = persist_turn(conversation, question, outcome)
    session.add_all([user_message, assistant_message])
    await session.commit()
    return CancelResponse(message_id=assistant_message.id)


@router.post("/run", summary="Запустить код из блока", dependencies=[WriteRateLimit])
async def run_code(
    payload: RunRequest,
    service: LabServiceDep,
    who: IdentityDep,
    ctx: ContextDep,
) -> RunResponse:
    """Выполняет код блока в песочнице учебной среды.

    Песочница та же, что у витрины `/lab`: контейнер на сессию, без сети, без
    записи на диск, со своими пределами. Отдельного пути исполнения для чата
    нет и быть не должно — иначе пределы и квоты пришлось бы поддерживать
    дважды, и однажды они разъехались бы.

    Аккаунта не требуется, как и на витрине: разделение даёт владелец, а не
    вход. Сессия своя у каждого блока — переменные соседнего блока в чате
    видеть незачем.
    """
    result = await service.execute(
        ExecuteRequest(
            language=payload.lang,
            code=payload.code,
            # Сессия одна на весь разговор, а не на блок: у чата их бывает
            # десяток, и своя песочница на каждый исчерпала бы потолок
            # читателя на третьем нажатии. Смешаться содержимому не даёт
            # `keep_state`: каждый блок считается с чистого листа, как
            # запуск файла.
            session_id="leo",
            keep_state=False,
            dataset_id=LEO_SQL_DATASET if payload.lang == "sql" else None,
        ),
        who,
    )
    return as_run_response(result, ctx.locale)


@router.get("/mood", summary="Мысль Leo для шапки панели")
async def read_mood(  # noqa: PLR0917 — все параметры суть зависимости FastAPI
    ctx: ContextDep,
    response: Response,
    redis: RedisDep,
    background: BackgroundTasks,
    guest: ViewerDep,
    viewer: Annotated[str | None, Query(max_length=64)] = None,
) -> MoodResponse:
    """Короткая реплика Leo на языке читателя.

    `viewer` — идентификатор браузера: по нему мысль подбирается из тех, что
    этому читателю ещё не показывали. Без него повтор однажды случится, но
    отказывать в мысли из-за отсутствия идентификатора незачем.

    Ответ уходит сразу из кэша, а пополнение пула ставится фоном: шапка не
    должна ждать провайдера, и уж тем более не должна из-за него пустовать.
    """
    # Панель открывается этим запросом, поэтому идентификатор гостя выдаётся
    # здесь: к моменту первого вопроса cookie уже стоит, и обмен не зависит от
    # того, доедет ли Set-Cookie вместе с потоковым ответом.
    ensure_guest_identity(response, guest)
    service = MoodService(redis)
    background.add_task(service.refill_if_needed, ctx.locale, viewer)
    return MoodResponse(text=await service.take(ctx.locale, viewer))


@router.get("/threads", summary="История диалогов")
async def list_threads(
    service: ServiceDep,
    viewer: ViewerDep,
    ctx: ContextDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[ThreadSummary]:
    """Диалоги обратившегося, свежие сверху.

    Запрос без опознанного обратившегося получает пустой список. Раньше он
    получал чужие: владение проверялось предикатом, который у пустого
    идентификатора совпадал с диалогами вошедших пользователей.
    """
    rows = await service.list_conversations(viewer, ctx.locale, limit)
    return [
        ThreadSummary(
            id=str(row.id),
            title=row.title,
            updated_at=row.updated_at.isoformat(),
            total_tokens=row.total_tokens,
        )
        for row in rows
    ]


@router.get("/threads/{conversation_id}", summary="Диалог целиком")
async def get_thread(
    conversation_id: UUID,
    service: ServiceDep,
    viewer: ViewerDep,
    ctx: ContextDep,
) -> ConversationRead:
    """Все реплики диалога вместе с блоками."""
    conversation = await service.get_conversation(conversation_id, viewer, ctx.locale)
    return ConversationRead.model_validate(conversation)


@router.post(
    "/feedback",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Оценить ответ",
    dependencies=[WriteRateLimit],
)
async def leave_feedback(
    payload: BlockFeedback,
    service: ServiceDep,
    viewer: ViewerDep,
    ctx: ContextDep,
) -> None:
    """Записывает оценку; отрицательная помечает диалог для разбора."""
    try:
        message_id = UUID(payload.message_id)
    except ValueError as exc:
        raise errors.no_answer(ctx.locale) from exc

    await service.leave_feedback(message_id, viewer, payload.rating, payload.reason, ctx.locale)
