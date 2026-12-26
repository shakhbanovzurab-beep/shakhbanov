"""Журнал Гонца: что поисковикам уже сказано и каждая отправка."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Index, Integer, SmallInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum


class UrlKind(StrEnum):
    """Что сообщается об адресе: он живой или его больше нет."""

    LIVE = "live"
    GONE = "gone"


class IndexNowUrl(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Адрес и последнее, что о нём сказано поисковикам.

    Строка хранит два состояния. `notified_*` — то, что уже отправлено и
    принято; по нему сверка понимает, изменилось ли что-нибудь с тех пор.
    `pending_*` — изменение, которое замечено, но ещё не отправлено: проверка
    ответа сайта не сошлась или поисковик не принял пачку.

    Проблемный адрес из очереди сам не уходит. Пока `problem` не пуст, он
    виден в `indexnow.sh status` и поднимает тревогу владельцу; снимает его
    только устранённая причина или человек командой `forget` с причиной.
    """

    __tablename__ = "indexnow_urls"
    __table_args__ = (Index("ix_indexnow_urls_url", "url", unique=True),)

    url: Mapped[str] = mapped_column(String(2048))
    notified_kind: Mapped[UrlKind | None] = mapped_column(str_enum(UrlKind), default=None)
    # `lastmod` карты сайта в момент отправки. Двигается только правкой
    # текста (T-42), поэтому повторная публикация без правки ничего не шлёт.
    notified_lastmod: Mapped[datetime | None] = mapped_column(default=None)
    notified_at: Mapped[datetime | None] = mapped_column(default=None)
    pending_kind: Mapped[UrlKind | None] = mapped_column(str_enum(UrlKind), default=None)
    pending_lastmod: Mapped[datetime | None] = mapped_column(default=None)
    problem: Mapped[str | None] = mapped_column(String(500), default=None)
    problem_since: Mapped[datetime | None] = mapped_column(default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class IndexNowBatch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Одна запись журнала: отправка, отказ, заведение журнала или снятие адреса.

    Список адресов хранится целиком: вопрос «сказали ли мы Яндексу про эту
    статью» решается чтением журнала, а не поиском по логам контейнера.
    """

    __tablename__ = "indexnow_batches"

    reason: Mapped[str] = mapped_column(String(32))
    outcome: Mapped[str] = mapped_column(String(32))
    url_count: Mapped[int] = mapped_column(Integer, default=0)
    urls: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status_code: Mapped[int | None] = mapped_column(SmallInteger, default=None)
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0)
    error: Mapped[str | None] = mapped_column(String(500), default=None)
