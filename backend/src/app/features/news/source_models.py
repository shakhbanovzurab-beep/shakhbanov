"""Новостная машина: кто говорит — источник, его доверие и каналы обнаружения."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.shared.enums import FeedKind, SourceKind


class NewsSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Издание, лаборатория или компания — тот, кто говорит."""

    __tablename__ = "news_sources"

    domain: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[SourceKind] = mapped_column(index=True)
    #: 1 — первоисточник, 2 — авторитетное издание, 3 — специализированное,
    #: 4 — не читается вовсе.
    tier: Mapped[int] = mapped_column(SmallInteger, index=True)

    # Организация, а не домен. Reuters и перепечатка Reuters на другом домене —
    # один голос, и считать их двумя независимыми подтверждениями нельзя.
    # Без этого поля проверка вырождается в подсчёт зеркал.
    org: Mapped[str] = mapped_column(String(200), index=True)

    language: Mapped[str] = mapped_column(String(8), default="en")
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
    homepage: Mapped[str | None] = mapped_column(String(500), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)

    trust: Mapped["NewsSourceTrust"] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        lazy="joined",
        uselist=False,
    )
    feeds: Mapped[list["NewsFeed"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )


class NewsSourceTrust(TimestampMixin, Base):
    """Как источник себя вёл — в отличие от того, кем он числится.

    Отдельная строка, а не колонки в источнике: авторитет издания меняется
    раз в год, а поведение — каждый прогон, и смешивать их в одной записи
    значит переписывать справочник ради счётчика.
    """

    __tablename__ = "news_source_trust"

    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_sources.id", ondelete="CASCADE"),
        primary_key=True,
    )
    #: Репутация издания. Ставится руками при заведении и меняется редко.
    authority: Mapped[float] = mapped_column(Float, default=0.5)
    #: Сглаженная доля случаев, когда сказанное подтвердилось независимо.
    accuracy: Mapped[float] = mapped_column(Float, default=0.5)
    #: Насколько даты источника совпадают с временем события. Ловит тех, кто
    #: датирует перепечатку сегодняшним днём.
    date_reliability: Mapped[float] = mapped_column(Float, default=0.5)

    published_seen: Mapped[int] = mapped_column(Integer, default=0)
    confirmed: Mapped[int] = mapped_column(Integer, default=0)
    retractions: Mapped[int] = mapped_column(Integer, default=0)

    blacklisted_at: Mapped[datetime | None] = mapped_column(default=None)
    blacklist_reason: Mapped[str | None] = mapped_column(Text, default=None)

    source: Mapped[NewsSource] = relationship(back_populates="trust")

    @property
    def score(self) -> float:
        """Итоговое доверие.

        Поведение не вправе поднять источник выше его репутации: подтверждаться
        может и жёлтая пресса, а авторитет — это ещё и ответственность за
        ошибку, которой у неё нет.
        """
        if self.blacklisted_at is not None:
            return 0.0
        raw = 0.45 * self.authority + 0.35 * self.accuracy + 0.20 * self.date_reliability
        return min(raw, self.authority)


class NewsFeed(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Канал обнаружения: лента, API или карта сайта."""

    __tablename__ = "news_feeds"
    # Ключ канала — адрес вместе с разделом, а не один адрес: разделы одного
    # издания живут в общей карте сайта, и у Anthropic это ровно так — новости
    # и исследования перечислены в одном файле. Пустая строка вместо NULL
    # потому, что PostgreSQL считает NULL различными и уникальность по такому
    # столбцу не работает вовсе.
    __table_args__ = (UniqueConstraint("url", "path_prefix"),)

    source_id: Mapped[UUID] = mapped_column(
        ForeignKey("news_sources.id", ondelete="CASCADE"),
        index=True,
    )
    kind: Mapped[FeedKind] = mapped_column()
    url: Mapped[str] = mapped_column(String(700), index=True)
    poll_interval_s: Mapped[int] = mapped_column(Integer, default=900)
    #: Раздел сайта, который нас интересует. Нужен карте сайта: она
    #: перечисляет сайт целиком, и без этого в кандидаты уехала бы страница
    #: тарифов. У ленты пусто — она уже раздел.
    path_prefix: Mapped[str] = mapped_column(String(200), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    # Условный запрос. Без него двести лент с интервалом в пять минут — это
    # пятьдесят семь тысяч полных загрузок в сутки вместо почти нуля.
    etag: Mapped[str | None] = mapped_column(String(300), default=None)
    modified_at: Mapped[str | None] = mapped_column(String(100), default=None)

    last_polled_at: Mapped[datetime | None] = mapped_column(default=None, index=True)
    last_item_at: Mapped[datetime | None] = mapped_column(default=None)
    failure_streak: Mapped[int] = mapped_column(SmallInteger, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, default=None)

    source: Mapped[NewsSource] = relationship(back_populates="feeds")


__all__ = [
    "NewsFeed",
    "NewsSource",
    "NewsSourceTrust",
]
