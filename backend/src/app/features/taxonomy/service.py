"""Разделы, теги и серии со счётчиками материалов."""

from datetime import UTC, datetime

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.posts.models import Post
from app.features.posts.queries import PostQueries
from app.features.taxonomy.models import Category, Series, Tag, post_tags
from app.features.taxonomy.schemas import CategoryRead, SeriesRead, TagRead
from app.shared.enums import Locale, PostStatus


def _counted(locale: Locale) -> ColumnElement[bool]:
    """Какой материал входит в счётчик: опубликованный и с версией на языке.

    Счётчик обязан совпадать с тем, что покажет страница раздела этой версии:
    английская серия «из пяти частей», в которой читатель найдёт две, — та же
    утечка чужого языка, только числом.
    """
    return (
        (Post.status == PostStatus.PUBLISHED)
        & (Post.published_at <= datetime.now(UTC))
        & PostQueries.in_locale(locale)
    )


class TaxonomyService:
    """Читает справочники вместе с числом опубликованных материалов.

    Теги и серии без материалов на языке читателя для него не существуют: их
    нет в списках, а страница такого тега отвечает 404. Разделы остаются все —
    это скелет кластеров, и их названия есть на обоих языках.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def categories(self, locale: Locale) -> list[CategoryRead]:
        """Разделы с числом материалов — питает указатель тем и фильтры."""
        rows = (
            await self._session.execute(
                select(Category, func.count(Post.id))
                .outerjoin(
                    Post,
                    (Post.category_id == Category.id) & _counted(locale),
                )
                .group_by(Category.id)
                .order_by(Category.position, Category.name_ru),
            )
        ).all()
        return [
            CategoryRead(
                id=category.id,
                slug=category.slug,
                name=category.name_en if locale == Locale.EN else category.name_ru,
                description=(
                    category.description_en if locale == Locale.EN else category.description_ru
                ),
                accent_color=category.accent_color,
                post_count=count,
            )
            for category, count in rows
        ]

    async def tags(self, locale: Locale, limit: int = 100) -> list[TagRead]:
        """Теги, отсортированные по числу материалов."""
        rows = (
            await self._session.execute(
                select(Tag, func.count(Post.id))
                .outerjoin(post_tags, post_tags.c.tag_id == Tag.id)
                .outerjoin(
                    Post,
                    (Post.id == post_tags.c.post_id) & _counted(locale),
                )
                .group_by(Tag.id)
                .having(func.count(Post.id) > 0)
                .order_by(func.count(Post.id).desc())
                .limit(limit),
            )
        ).all()
        return [
            TagRead(
                id=tag.id,
                slug=tag.slug,
                name=tag.name_en if locale == Locale.EN else tag.name_ru,
                post_count=count,
            )
            for tag, count in rows
        ]

    async def tag_by_slug(self, slug: str, locale: Locale) -> TagRead:
        """Один тег со счётчиком — для его собственной страницы."""
        row = (
            await self._session.execute(
                select(Tag, func.count(Post.id))
                .outerjoin(post_tags, post_tags.c.tag_id == Tag.id)
                .outerjoin(
                    Post,
                    (Post.id == post_tags.c.post_id) & _counted(locale),
                )
                .where(Tag.slug == slug)
                .group_by(Tag.id),
            )
        ).one_or_none()
        if row is None or row[1] == 0:
            raise NotFoundError(f"Тег «{slug}» не найден")
        tag, count = row
        return TagRead(
            id=tag.id,
            slug=tag.slug,
            name=tag.name_en if locale == Locale.EN else tag.name_ru,
            post_count=count,
        )

    async def series(self, locale: Locale) -> list[SeriesRead]:
        """Серии в порядке, заданном редакцией."""
        rows = (
            await self._session.execute(
                select(Series, func.count(Post.id))
                .outerjoin(
                    Post,
                    (Post.series_id == Series.id) & _counted(locale),
                )
                .group_by(Series.id)
                .having(func.count(Post.id) > 0)
                .order_by(Series.position, Series.title_ru),
            )
        ).all()
        return [
            SeriesRead(
                id=item.id,
                slug=item.slug,
                title=item.title_en if locale == Locale.EN else item.title_ru,
                description=(
                    item.description_en if locale == Locale.EN else item.description_ru
                ),
                post_count=count,
                position=item.position,
            )
            for item, count in rows
        ]
