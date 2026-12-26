"""Схемы комментариев и модерации."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.core.pagination import Page
from app.shared.enums import ModerationStatus

# Видимая длина комментария — из настроек; её считает сервис по уже
# нормализованному тексту. Поле принимает с запасом: невидимые символы и
# комбинирующие метки нормализация выбрасывает, и строка на входе законно
# бывает длиннее итоговой. Потолок сырого ввода при этом нужен, иначе на
# нормализацию мегабайта чужого текста уйдёт процессорное время.
MAX_COMMENT_CHARS = settings.comment_max_chars
MAX_RAW_COMMENT_CHARS = MAX_COMMENT_CHARS * 4
MAX_ATTACHMENTS = 5


class AttachmentRead(BaseModel):
    """Файл, приложенный к комментарию."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_name: str
    file_size: int
    content_type: str
    url: str


class CommentAuthor(BaseModel):
    """Автор комментария — аккаунт или гость."""

    id: UUID | None = None
    display_name: str
    slug: str | None = None
    avatar_url: str | None = None
    is_blog_author: bool = False


class CommentRead(BaseModel):
    """Комментарий в дереве обсуждения."""

    id: UUID
    author: CommentAuthor
    body_html: str
    created_at: datetime
    depth: int
    ups: int = 0
    downs: int = 0
    my_vote: int = 0
    is_top: bool = False
    # Свой комментарий и ещё не истёкшее окно правки: по этим двум признакам
    # интерфейс решает, показывать ли «Изменить» и «Удалить». Само правило
    # живёт на бэкенде — клиент его не переизобретает и обойти не может.
    is_mine: bool = False
    can_edit: bool = False
    attachments: list[AttachmentRead] = Field(default_factory=list)
    replies: list["CommentRead"] = Field(default_factory=list)


class CommentPage(Page[CommentRead]):
    """Страница веток обсуждения вместе с числом всех его комментариев.

    `total` считает корневые ветки — по нему листают. Под заголовком читателю
    нужно другое: сколько комментариев он увидит, ответы тоже. Прежде там
    стояло `total`, и ветка из комментария с ответом показывала «1».
    """

    count: int


class CommentCreate(BaseModel):
    """Новый комментарий."""

    body_md: Annotated[str, Field(min_length=1, max_length=MAX_RAW_COMMENT_CHARS)]
    parent_id: UUID | None = None
    attachment_ids: Annotated[list[UUID], Field(max_length=MAX_ATTACHMENTS)] = Field(
        default_factory=list,
    )


class CommentUpdate(BaseModel):
    """Новая редакция комментария."""

    body_md: Annotated[str, Field(min_length=1, max_length=MAX_RAW_COMMENT_CHARS)]


class CommentSubmitted(BaseModel):
    """Ответ на попытку оставить комментарий."""

    id: UUID
    status: ModerationStatus


class VoteRequest(BaseModel):
    """Голос за комментарий: +1, -1 или 0 для отмены."""

    value: Annotated[int, Field(ge=-1, le=1)]


class VoteResult(BaseModel):
    """Счётчики после голоса."""

    ups: int
    downs: int
    my_vote: int


class ModerationItem(BaseModel):
    """Строка очереди премодерации с подсказкой Leo."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_name: str
    author_initials: str
    post_title: str
    post_slug: str
    body_md: str
    created_at: datetime
    status: ModerationStatus
    ai_spam_score: float | None = None
    ai_toxicity_score: float | None = None
    ai_verdict: str | None = None
    flag_label: str


class ModerationDecision(BaseModel):
    """Решение модератора."""

    status: ModerationStatus
    reason: Annotated[str | None, Field(max_length=500)] = None


class MyComment(BaseModel):
    """Строка раздела «Комментарии» в кабинете.

    Показывает и то, что видно читателям, и то, что не видно: ждущую
    модерации реплику и отклонённую. Кабинет отвечает на вопрос «что я
    написал и что с этим стало», и умолчать об отклонённом значило бы сделать
    вид, что текста не было.
    """

    id: UUID
    body_md: str
    body_html: str
    status: ModerationStatus
    created_at: datetime
    ups: int
    downs: int
    replies_count: int
    can_edit: bool
    post_title: str | None = None
    post_slug: str | None = None
    # Материал мог уйти в архив или в черновики уже после обсуждения. Ссылка
    # на него в этом случае вела бы на 404 — честнее сказать об этом заранее.
    post_available: bool = True
    url: str | None = None
