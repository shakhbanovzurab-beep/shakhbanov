"""Общие части запросов к материалам: что считается опубликованным, сортировка и фильтры."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload
from sqlalchemy.sql.base import ExecutableOption

from app.features.posts.models import Post, PostStats, PostTranslation
from app.features.posts.schemas import PostListFilters, SortOrder
from app.features.taxonomy.models import Category, Series, Tag, post_tags
from app.features.users.models import User
from app.shared.enums import Locale, PostStatus
from app.shared.fulltext import search_config


class PostQueries:
    """Сессия запроса и построители запросов, общие для чтения и подборок."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def in_locale(locale: Locale) -> ColumnElement[bool]:
        """У материала есть версия на этом языке.

        Граница языков проходит здесь, в запросе, а не в сборке карточки:
        материал без версии на языке читателя для него не существует — его нет
        в ленте, в счётчике страниц, в похожих и в рекомендациях. Фильтр после
        выборки дал бы короткие страницы и `total`, который врёт.
        """
        # Псевдоним и явная корреляция: в поиске переводы уже стоят во внешнем
        # запросе, и без них подзапрос коррелировал бы их тоже — и остался бы
        # вовсе без FROM.
        version = aliased(PostTranslation)
        return (
            select(version.id)
            .where(version.post_id == Post.id, version.locale == locale)
            .correlate(Post)
            .exists()
        )

    @classmethod
    def _published(
        cls,
        *,
        now: datetime | None = None,
        locale: Locale | None = None,
    ) -> Select[tuple[Post]]:
        """Базовый запрос по опубликованным материалам.

        Момент времени можно передать снаружи: страница и её счётчик обязаны
        считать «сейчас» одинаково, иначе на границе публикации итог и список
        расходятся. Язык передаёт каждая читательская выдача; без него запрос
        нужен только служебным путям, которым важен материал, а не версия.
        """
        moment = now or datetime.now(UTC)
        stmt = (
            select(Post)
            .where(Post.status == PostStatus.PUBLISHED, Post.published_at <= moment)
            .options(
                selectinload(Post.translations),
                selectinload(Post.tags),
            )
        )
        return stmt.where(cls.in_locale(locale)) if locale is not None else stmt

    @staticmethod
    def _with_body() -> tuple[ExecutableOption, ...]:
        """Опции для страницы статьи: тело материала нужно целиком."""
        return (
            selectinload(Post.translations).undefer(PostTranslation.body_md),
            selectinload(Post.translations).undefer(PostTranslation.body_html),
            selectinload(Post.translations).undefer(PostTranslation.toc),
            selectinload(Post.tags),
        )

    @staticmethod
    def by_popularity() -> tuple[ColumnElement[Any], ...]:
        """Порядок «популярное»: больше просмотров — выше, при равенстве свежее.

        Раньше здесь стоял `trending_score`, но его не считает ни одна задача:
        у всех материалов он 0, и «Популярные» молча совпадали со «Свежими».
        Просмотры же считаются на каждое чтение — по ним и сортируем, пока не
        появится настоящий расчёт тренда.
        """
        return (PostStats.views.desc(), Post.published_at.desc())

    @classmethod
    def _apply_sort(cls, stmt: Select[tuple[Post]], sort: SortOrder) -> Select[tuple[Post]]:
        """Добавляет порядок: свежие, популярные или самые обсуждаемые."""
        if sort == "popular":
            return stmt.join(PostStats, PostStats.post_id == Post.id).order_by(*cls.by_popularity())
        if sort == "discussed":
            return stmt.join(PostStats, PostStats.post_id == Post.id).order_by(
                PostStats.comments.desc(),
                Post.published_at.desc(),
            )
        return stmt.order_by(Post.published_at.desc())

    def _apply_filters[T: tuple[Any, ...]](
        self,
        stmt: Select[T],
        filters: PostListFilters,
        locale: Locale,
    ) -> Select[T]:
        """Накладывает язык и фильтры раздела, тега, серии и текстового запроса."""
        stmt = stmt.where(self.in_locale(locale))
        if filters.category:
            stmt = stmt.join(Category, Category.id == Post.category_id).where(
                Category.slug == filters.category,
            )
        if filters.exclude_category:
            # Подзапросом, а не соединением: фильтр уживается с `category`, а
            # материал без раздела под исключение не попадает.
            excluded = select(Category.id).where(Category.slug == filters.exclude_category)
            stmt = stmt.where(
                or_(Post.category_id.is_(None), Post.category_id.not_in(excluded)),
            )
        if filters.series:
            stmt = stmt.join(Series, Series.id == Post.series_id).where(
                Series.slug == filters.series,
            )
        if filters.author:
            stmt = stmt.join(User, User.id == Post.author_id).where(
                User.slug == filters.author,
            )
        if filters.tag:
            stmt = stmt.join(post_tags, post_tags.c.post_id == Post.id).join(
                Tag,
                and_(Tag.id == post_tags.c.tag_id, Tag.slug == filters.tag),
            )
        if filters.query:
            # Запрос идёт по хранимому tsvector с GIN-индексом, а не подстрокой.
            # `ILIKE '%…%'` неиндексируем по построению: на публичном
            # эндпоинте без аутентификации это был последовательный просмотр
            # таблицы переводов на каждый запрос — то есть однострочный способ
            # занять базу.
            stmt = stmt.join(
                PostTranslation,
                and_(
                    PostTranslation.post_id == Post.id,
                    PostTranslation.locale == locale,
                ),
            ).where(
                PostTranslation.search_vector.op("@@")(
                    func.websearch_to_tsquery(search_config(locale), filters.query.strip()),
                ),
            )
        return stmt
