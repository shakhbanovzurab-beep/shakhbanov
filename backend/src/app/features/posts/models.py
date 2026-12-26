"""Материалы блога: сам пост, переводы и агрегаты для RecSys."""

from datetime import date, datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.features.taxonomy.models import Category, Series, Tag, post_tags
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus

if TYPE_CHECKING:
    from app.features.comments.models import Comment


class Post(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Материал блога. Языконезависимая часть; тексты — в `PostTranslation`."""

    __tablename__ = "posts"
    __table_args__ = (
        Index("ix_posts_status_published", "status", "published_at"),
        Index("ix_posts_category_published", "category_id", "published_at"),
        # Частичный: опубликованных материалов в каталоге меньшинство, а лента
        # читает только их. Индекс по всей таблице рос бы вместе с черновиками
        # и корзиной, то есть с историей, а не с рабочим набором.
        Index(
            "ix_posts_live",
            text("published_at DESC"),
            postgresql_where=text("status = 'published'"),
        ),
    )

    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    status: Mapped[PostStatus] = mapped_column(default=PostStatus.DRAFT, index=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    # Кто внёс последнюю правку. У модерации комментариев такой след был с
    # самого начала (`moderated_by_id`), а у материалов — самого дорогого по
    # последствиям действия в системе — не было никакого: `updated_at`
    # говорил «когда», но не «кто».
    edited_by_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    category_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"),
        default=None,
    )
    series_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("series.id", ondelete="SET NULL"),
        default=None,
        index=True,
    )
    series_position: Mapped[int | None] = mapped_column(SmallInteger, default=None)

    cover_url: Mapped[str | None] = mapped_column(String(512), default=None)
    og_image_url: Mapped[str | None] = mapped_column(String(512), default=None)
    canonical_url: Mapped[str | None] = mapped_column(String(512), default=None)
    is_indexable: Mapped[bool] = mapped_column(Boolean, default=True)

    published_at: Mapped[datetime | None] = mapped_column(default=None, index=True)
    # Дата содержательной правки, отдельно от `updated_at`.
    #
    # `updated_at` — служебная метка строки: её двигает любая запись, включая
    # денормализацию счётчиков и переиндексацию. Как сигнал свежести она
    # бесполезна и вредна: Google перестаёт доверять `lastmod` на хосте, где
    # тот меняется без изменений текста. Здесь же — только правки заголовка,
    # лида и тела материала; из этого поля берутся `dateModified`,
    # `article:modified_time` и `lastmod` карты сайта.
    content_updated_at: Mapped[datetime | None] = mapped_column(default=None)
    scheduled_at: Mapped[datetime | None] = mapped_column(default=None)

    # --- Контентные признаки: вход item-башни ---
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    reading_time_minutes: Mapped[int] = mapped_column(SmallInteger, default=1)
    code_block_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    math_block_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    image_count: Mapped[int] = mapped_column(SmallInteger, default=0)
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)

    author: Mapped[User] = relationship(lazy="joined", foreign_keys=[author_id])
    category: Mapped[Category | None] = relationship(back_populates="posts", lazy="joined")
    series: Mapped[Series | None] = relationship(back_populates="posts", lazy="joined")
    tags: Mapped[list[Tag]] = relationship(secondary=post_tags, back_populates="posts")
    translations: Mapped[list["PostTranslation"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    stats: Mapped["PostStats"] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        lazy="joined",
        uselist=False,
    )
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
    )
    slug_history: Mapped[list["PostSlugHistory"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
    )

    def translation(self, locale: Locale) -> "PostTranslation | None":
        """Возвращает перевод под нужный язык без дополнительного запроса."""
        for tr in self.translations:
            if tr.locale == locale:
                return tr
        return None

    @property
    def is_public(self) -> bool:
        """Материал виден анонимному читателю."""
        return self.status == PostStatus.PUBLISHED and self.published_at is not None


# Поисковый вектор строки. Считается при записи, а не при каждом запросе:
# иначе PostgreSQL пересобирает to_tsvector по телу каждой статьи в момент
# поиска и обязан прочитать все строки — на сотне материалов это незаметно,
# на тысяче превращается в последовательный скан.
# Веса те же, что раньше считались на лету: заголовок важнее лида, лид важнее
# тела, иначе упоминание слова в подвале статьи весит как заголовок.
_SEARCH_WEIGHTS = (("title", "A"), ("lead", "B"), ("body_md", "C"))


def _weighted_vector(config: str) -> str:
    """Взвешенный tsvector строки под конкретный словарь PostgreSQL."""
    return " || ".join(
        f"setweight(to_tsvector('{config}', coalesce({column}, '')), '{weight}')"
        for column, weight in _SEARCH_WEIGHTS
    )


# Словарь выбирается по языку самой строки. Ветвление стоит снаружи вызовов
# to_tsvector, а не в аргументе: имя словаря обязано быть литералом на месте,
# иначе выражение перестаёт быть immutable и PostgreSQL отвергает
# GENERATED-столбец.
SEARCH_VECTOR_SQL = (
    f"CASE WHEN locale = 'en' THEN {_weighted_vector('english')} "
    f"ELSE {_weighted_vector('russian')} END"
)


class PostTranslation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Языковая версия материала вместе с её SEO-полями."""

    __tablename__ = "post_translations"
    __table_args__ = (
        UniqueConstraint("post_id", "locale", name="post_locale"),
        # Адрес уникален внутри языка, а не по всей таблице: русская и
        # английская версии одного материала вправе жить по одному слагу,
        # когда транслитерировать нечего (`deploy-redash`), и различаются
        # тогда только префиксом языка.
        UniqueConstraint("locale", "slug", name="post_translation_locale_slug"),
        # GIN — единственный индекс, умеющий отвечать на @@ по tsvector.
        Index(
            "ix_post_translations_search_vector",
            "search_vector",
            postgresql_using="gin",
        ),
    )

    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    locale: Mapped[Locale] = mapped_column(index=True)

    # Публичный адрес именно этой языковой версии.
    #
    # `posts.slug` остаётся опознавателем материала — он стоит в путях API, в
    # тегах кэша и в ссылках писем, — но читателю показывается адрес его
    # языка. Транслитерация кириллицы в англоязычной выдаче не значит ничего:
    # `lebon-psihologiya-narodov-i-mass` не даёт ни ключевого слова, ни
    # понимания темы ни человеку в поисковой строке, ни краулеру. Поэтому
    # английская версия живёт по английскому слагу, а русская — по своему.
    slug: Mapped[str] = mapped_column(String(200), index=True)

    title: Mapped[str] = mapped_column(String(300))
    lead: Mapped[str] = mapped_column(Text)
    # Текст материала откладывается. Переводы грузятся `selectin` вместе с
    # каждой карточкой ленты, а карточке нужны только заголовок и лид: на
    # стенде одна строка перевода весит около сорока трёх килобайт, и запрос
    # сотни карточек тянул из базы четыре мегабайта текста, чтобы выбросить
    # его сразу после чтения двух полей. Страница статьи снимает отсрочку
    # явным `undefer` — см. `PostRepository`.
    body_md: Mapped[str] = mapped_column(Text, deferred=True)
    body_html: Mapped[str] = mapped_column(Text, deferred=True)
    toc: Mapped[str | None] = mapped_column(Text, default=None, deferred=True)

    seo_title: Mapped[str | None] = mapped_column(String(300), default=None)
    seo_description: Mapped[str | None] = mapped_column(String(500), default=None)
    seo_keywords: Mapped[str | None] = mapped_column(String(500), default=None)
    og_title: Mapped[str | None] = mapped_column(String(300), default=None)
    og_description: Mapped[str | None] = mapped_column(String(500), default=None)

    # Опровержение этой версии (N-02): дата и две части — что было неверно и
    # что верно. Пусто — опровержения нет. Пишется из файла, как и всё
    # остальное (`correction` в front matter).
    correction_on: Mapped[date | None] = mapped_column(Date, default=None)
    correction_wrong: Mapped[str | None] = mapped_column(Text, default=None)
    correction_right: Mapped[str | None] = mapped_column(Text, default=None)

    # deferred: столбец нужен только внутри SQL. Переводы грузятся selectin
    # вместе с каждой карточкой ленты, и без отсрочки в каждый такой запрос
    # приезжал бы tsvector целой статьи, который никто не читает.
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(SEARCH_VECTOR_SQL, persisted=True),
        nullable=False,
        deferred=True,
    )

    post: Mapped[Post] = relationship(back_populates="translations")

    @property
    def effective_seo_title(self) -> str:
        """SEO-заголовок с откатом на обычный заголовок."""
        return self.seo_title or self.title

    @property
    def effective_seo_description(self) -> str:
        """Описание для выдачи с откатом на лид."""
        return self.seo_description or self.lead


class PostSlugHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Прежние адреса материала: с них уходит 301 на текущий.

    Слаг меняется редко, но каждая правка без этой таблицы обнуляла бы
    ссылочный вес страницы и отдавала бы 404 всем, кто пришёл по старой
    ссылке. Хранится именно старый адрес, а не пара «откуда-куда»: цель
    всегда берётся из `posts.slug`, поэтому цепочка редиректов невозможна
    в принципе — сколько бы раз адрес ни менялся, прыжок остаётся один.
    """

    __tablename__ = "post_slug_history"

    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True)

    post: Mapped[Post] = relationship(back_populates="slug_history")


class PostStats(TimestampMixin, Base):
    """Денормализованные счётчики: читаются на каждой карточке, пишутся при приёме событий."""

    __tablename__ = "post_stats"

    # Без index=True: первичный ключ уже создаёт уникальный индекс по этому
    # столбцу, а второй такой же занимал бы место и замедлял запись, ничего
    # не ускоряя.
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    views: Mapped[int] = mapped_column(BigInteger, default=0)
    unique_readers: Mapped[int] = mapped_column(BigInteger, default=0)
    completions: Mapped[int] = mapped_column(BigInteger, default=0)
    favorites: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    reactions: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[int] = mapped_column(Integer, default=0)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    avg_scroll_depth: Mapped[float] = mapped_column(Float, default=0.0)
    completion_rate: Mapped[float] = mapped_column(Float, default=0.0)
    trending_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)

    # Сколько всего читали материал и сколько раз о чтении отчитались.
    # Пара нужна как знаменатель: без неё среднее время нечем нормировать,
    # а пересчитывать его по `behavior_events` на каждой карточке слишком дорого.
    total_dwell_seconds: Mapped[int] = mapped_column(BigInteger, default=0)
    read_sessions: Mapped[int] = mapped_column(BigInteger, default=0)

    post: Mapped[Post] = relationship(back_populates="stats")

    @property
    def avg_dwell_seconds(self) -> float:
        """Средняя продолжительность чтения в секундах."""
        if self.read_sessions <= 0:
            return 0.0
        return round(self.total_dwell_seconds / self.read_sessions, 1)


class ReadingProgress(TimestampMixin, Base):
    """Прогресс чтения: питает блок «Продолжить чтение» и user-башню."""

    __tablename__ = "reading_progress"
    __table_args__ = (Index("ix_reading_progress_user_updated", "user_id", "updated_at"),)

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    percent: Mapped[float] = mapped_column(Float, default=0.0)
    seconds_spent: Mapped[int] = mapped_column(Integer, default=0)
    max_scroll_depth: Mapped[float] = mapped_column(Float, default=0.0)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)
    # Якорь раздела, до которого читатель дошёл: доля прокрутки говорит, сколько
    # осталось, но не говорит, куда вернуться. Хранится идентификатор заголовка,
    # а не пиксели: разметка перевёрстывается на каждой ширине экрана, а раздел
    # остаётся тем же.
    anchor: Mapped[str | None] = mapped_column(String(120), default=None)
    # Предложение, на котором читатель остановился, — общая единица чтения и
    # слушания. Доля прокрутки и якорь раздела говорят, сколько осталось и в
    # каком разделе читатель был, но перевести их в секунды звука нечем:
    # высота абзаца зависит от ширины экрана, а раздел длится минуты. Номер
    # предложения переводится в обе стороны точно — в метку времени по ленте
    # озвучки и в место на странице по пометке `data-s`.
    segment: Mapped[int | None] = mapped_column(Integer, default=None)
