"""Схемы уведомлений."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.shared.enums import NotificationKind


class NotificationActor(BaseModel):
    """Кто совершил действие. Отсутствует у системных уведомлений."""

    display_name: str
    slug: str | None = None
    avatar_url: str | None = None


class NotificationRead(BaseModel):
    """Строка ленты уведомлений.

    Строка самодостаточна: имя, выдержка и название материала лежат в ней
    самой, а не собираются джойнами на каждый показ. Так лента переживает и
    удаление источника, и уход автора реплики, и стоит один запрос вместо
    трёх.
    """

    id: UUID
    kind: NotificationKind
    actor: NotificationActor | None = None
    # Что произошло, словами на языке читателя.
    title: str
    # Выдержка из ответа или текст системного сообщения.
    excerpt: str | None = None
    post_title: str | None = None
    post_slug: str | None = None
    comment_id: UUID | None = None
    # Куда ведёт нажатие: адрес материала с якорем на реплику.
    url: str | None = None
    created_at: datetime
    is_unread: bool
    # Сколько одинаковых событий свёрнуто в эту строку. Единица — обычное
    # одиночное уведомление.
    group_count: int = 1
    # Идентификаторы, которые схлопнулись в строку: «прочитать» и «удалить»
    # обязаны действовать на всю группу, а не на её верхушку.
    group_ids: list[UUID] = []


class UnreadCount(BaseModel):
    """Счётчик непрочитанных для бейджа."""

    unread: int
