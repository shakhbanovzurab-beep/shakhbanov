"""Схемы диалогов с Leo."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.features.leo.blocks import Block
from app.features.leo.commands import CommandOutcome
from app.features.leo.page import PageContext
from app.shared.enums import Locale

MAX_QUESTION_CHARS = 4000

BlockKind = Literal["text", "code", "math", "table", "chart", "citation"]


class Citation(BaseModel):
    """Ссылка на материал блога, на котором основан ответ."""

    slug: str
    title: str
    meta: str | None = None


class TraceStep(BaseModel):
    """Шаг трассировки: что именно делал агент."""

    label: str
    tool: str | None = None
    duration_ms: int = 0
    is_error: bool = False


class MessageRead(BaseModel):
    """Реплика диалога для фронтенда."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    blocks: list[Block] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    created_at: datetime

    @field_validator("blocks", "citations", mode="before")
    @classmethod
    def _empty_when_absent(cls, value: object) -> object:
        """NULL из JSONB — это пустой список, а не отсутствие поля.

        Реплика читателя блоков и цитат не имеет, и в базе оба столбца лежат
        пустыми. Схема требовала список, и чтение диалога падало валидацией:
        `GET /leo/threads/{id}` отвечал пятисоткой на любой существующий
        диалог — включая собственный диалог владельца.
        """
        return [] if value is None else value


class ConversationRead(BaseModel):
    """Диалог целиком."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None = None
    locale: Locale
    created_at: datetime
    messages: list[MessageRead] = Field(default_factory=list)


class ConversationBrief(BaseModel):
    """Строка списка диалогов."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str | None = None
    updated_at: datetime
    total_tokens: int


class AskRequest(BaseModel):
    """Вопрос к Leo."""

    question: Annotated[str, Field(min_length=1, max_length=MAX_QUESTION_CHARS)]
    conversation_id: UUID | None = None
    context_post_slug: Annotated[str | None, Field(max_length=200)] = None
    # Что открыто у читателя в момент вопроса. Необязательно: вопрос приходит
    # и со страниц без интерактивных блоков, и оттуда, где контекст собрать
    # нечем. Пусто — агент отвечает по материалам, как и раньше.
    page: PageContext | None = None


class CancelRequest(BaseModel):
    """Просьба остановить начатый ход.

    Отдельным запросом, а не обрывом потока: обрыв соединения ничего не
    гарантирует — вкладку могли закрыть, сеть могла моргнуть, — а читателю
    нужно, чтобы работа именно прекратилась и след её остался в журнале.
    """

    conversation_id: UUID


class CancelResponse(BaseModel):
    """Чем кончилась отмена: реплика записана или останавливать было нечего."""

    message_id: UUID | None = None


class ResumeRequest(BaseModel):
    """Квитанция о команде: чем закончилось то, что агент попросил сделать.

    Приходит после того, как поток остановился на команде. Диалог называется
    явно — граф возобновляется по своему потоку, а не по тому, кто первый
    постучался.
    """

    conversation_id: UUID
    call_id: Annotated[str, Field(min_length=1, max_length=128)]
    outcome: CommandOutcome


class FeedbackRequest(BaseModel):
    """Оценка ответа или жалоба."""

    rating: Annotated[int, Field(ge=-1, le=1)]
    reason: Annotated[str | None, Field(max_length=2000)] = None


class AgentActionRead(BaseModel):
    """Строка журнала действий агента для админки.

    Здесь есть код читателя — «что было» и «что стало». Раздел закрыт правами
    администратора ровно поэтому: журнал показывает содержимое чужого
    ноутбука, и открывать его шире, чем диалог, было бы странно.
    """

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    created_at: datetime
    action: str
    block_id: str | None = None
    ok: bool
    note: str | None = None
    before: str | None = None
    after: str | None = None


class LeoUsageStats(BaseModel):
    """Сводка для админки: диалоги, длина, расход, жалобы."""

    conversations_7d: int
    average_turns: float
    cost_usd_7d: float
    complaints_open: int


class MoodResponse(BaseModel):
    """Ответ GET /leo/mood: одна мысль Leo для шапки панели."""

    text: str
