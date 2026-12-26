"""Новостная машина: реестр участников и их роли в событиях."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ARRAY, Float, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import NewsEntityKind

if TYPE_CHECKING:
    from app.features.news.models import NewsEvent


class NewsEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Нормализованное имя: компания, продукт, человек, страна.

    Реестр нужен трижды: как мера значимости события, как материал для
    перелинковки и как `about`/`mentions` в разметке. Значимость ставится
    руками — вопрос «насколько важно, что это сказал именно он» редакционный,
    и выводить его из частоты упоминаний значит путать важность с шумом.
    """

    __tablename__ = "news_entities"

    kind: Mapped[NewsEntityKind] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    #: Как это имя пишут в текстах. Нормализация ищет по этому списку, а не по
    #: названию: «OpenAI», «Open AI» и «ChatGPT-maker» — один участник.
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String(120)), default=list)
    #: 0..1. Наверху те, чьё действие само по себе новость.
    importance: Mapped[float] = mapped_column(Float, default=0.3)
    wikidata_id: Mapped[str | None] = mapped_column(String(32), default=None)


class NewsEventEntity(TimestampMixin, Base):
    """Участник события и его роль в нём."""

    __tablename__ = "news_event_entities"
    # Составной ключ индексирует только первую колонку. Обратный вопрос — «в
    # каких событиях участвовал этот игрок» — задаётся при перелинковке, и без
    # своего индекса он читал бы таблицу целиком.
    __table_args__ = (Index("ix_news_event_entities_entity_id", "entity_id"),)

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    entity_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_entities.id", ondelete="CASCADE"),
        primary_key=True,
    )
    #: `actor` — тот, кто действует, `subject` — то, с чем действие произошло,
    #: `mention` — просто упомянут. Различие не косметическое: событие об
    #: OpenAI и событие, где OpenAI упомянут, — разные новости.
    role: Mapped[str] = mapped_column(String(16), default="mention")

    event: Mapped["NewsEvent"] = relationship(back_populates="entities")
    entity: Mapped[NewsEntity] = relationship(lazy="joined")


__all__ = [
    "NewsEntity",
    "NewsEventEntity",
]
