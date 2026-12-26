"""Подборки материалов: похожие, соседи по серии, популярные и свежие."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select

from app.features.posts.models import Post, PostStats
from app.features.posts.queries import PostQueries
from app.features.taxonomy.models import post_tags
from app.shared.enums import Locale, PostStatus

# Во сколько раз шире кандидатов берём под перелинковку. Ранжирование идёт по
# уже отобранным материалам, а не по всему каталогу.
_RELATED_POOL_FACTOR = 4


class PostSelections(PostQueries):
    """Подбирает материалы для перелинковки и витрин."""

    async def list_related(self, post: Post, limit: int, locale: Locale) -> list[Post]:
        """Похожие материалы на языке читателя — общие теги, затем раздел, затем свежее.

        Выдача обязана быть одинаковой для всех и устойчивой во времени:
        этот блок читают не только люди, но и краулеры, и перелинковка,
        которая меняется от читателя к читателю, ссылочный вес не передаёт.
        Поэтому здесь не рекомендатель, а детерминированный запрос.

        Кандидаты отбираются, а не ранжируются целиком. Прежняя версия ставила
        коррелированный подзапрос в `ORDER BY`: PostgreSQL обязан вычислить его
        для каждой строки-кандидата, прежде чем сортировать, поэтому `LIMIT`
        не отсекал ничего, а `post_tags.tag_id` был вдобавок без индекса. На
        каждый просмотр статьи — самый частый тип страницы на сайте —
        приходился проход по всему каталогу.

        Теперь три ограниченных запроса по индексам: сначала материалы с общими
        тегами, затем свой раздел, затем свежие. Каждый следующий добирает
        только недостающее.
        """
        picked: dict[UUID, Post] = {}

        for candidate in await self._by_shared_tags(post, limit * _RELATED_POOL_FACTOR, locale):
            picked.setdefault(candidate.id, candidate)

        if len(picked) < limit and post.category_id is not None:
            same_category = (
                self._published(locale=locale)
                .where(
                    Post.id != post.id,
                    Post.id.notin_(picked.keys() or {post.id}),
                    Post.category_id == post.category_id,
                )
                .order_by(Post.published_at.desc())
                .limit(limit - len(picked))
            )
            for candidate in (await self._session.scalars(same_category)).unique().all():
                picked.setdefault(candidate.id, candidate)

        if len(picked) < limit:
            fresh = (
                self._published(locale=locale)
                .where(Post.id != post.id, Post.id.notin_(picked.keys() or {post.id}))
                .order_by(Post.published_at.desc())
                .limit(limit - len(picked))
            )
            for candidate in (await self._session.scalars(fresh)).unique().all():
                picked.setdefault(candidate.id, candidate)

        return list(picked.values())[:limit]

    async def _by_shared_tags(self, post: Post, limit: int, locale: Locale) -> Sequence[Post]:
        """Материалы с наибольшим числом общих тегов.

        Запрос идёт от таблицы связей: `post_tags.tag_id` индексирован, поэтому
        просматриваются только строки нужных тегов, а не весь каталог.
        """
        tag_ids = [tag.id for tag in post.tags]
        if not tag_ids:
            return []

        ranked = (
            select(post_tags.c.post_id, func.count().label("shared"))
            .where(post_tags.c.tag_id.in_(tag_ids), post_tags.c.post_id != post.id)
            .group_by(post_tags.c.post_id)
            .order_by(func.count().desc())
            .limit(limit)
            .subquery()
        )
        stmt = (
            self._published(locale=locale)
            .join(ranked, ranked.c.post_id == Post.id)
            .order_by(ranked.c.shared.desc(), Post.published_at.desc())
        )
        return (await self._session.scalars(stmt)).unique().all()

    async def list_series_neighbours(self, post: Post, locale: Locale) -> Sequence[Post]:
        """Соседние материалы серии на языке читателя — для навигации внутри цикла."""
        if post.series_id is None:
            return []
        stmt = (
            self._published(locale=locale)
            .where(Post.series_id == post.series_id, Post.id != post.id)
            .order_by(Post.series_position)
        )
        return (await self._session.scalars(stmt)).unique().all()

    async def list_popular(self, limit: int, locale: Locale, *, days: int = 30) -> Sequence[Post]:
        """Самые читаемые за окно — холодный старт и блок «Читают чаще всего»."""
        since = datetime.now(UTC) - timedelta(days=days)
        stmt = (
            self._published(locale=locale)
            .join(PostStats, PostStats.post_id == Post.id)
            .where(Post.published_at >= since)
            .order_by(*self.by_popularity())
            .limit(limit)
        )
        rows = (await self._session.scalars(stmt)).unique().all()
        if rows:
            return rows
        fallback = (
            self._published(locale=locale)
            .join(PostStats, PostStats.post_id == Post.id)
            .order_by(*self.by_popularity())
            .limit(limit)
        )
        return (await self._session.scalars(fallback)).unique().all()

    async def list_fresh(self, limit: int, locale: Locale) -> Sequence[Post]:
        """Свежие материалы — вторая стратегия холодного старта."""
        stmt = self._published(locale=locale).order_by(Post.published_at.desc()).limit(limit)
        return (await self._session.scalars(stmt)).unique().all()

    async def count_in_series(self, series_id: UUID, locale: Locale) -> int:
        """Число опубликованных материалов серии на языке читателя.

        «Часть 2 из 5» обязана считать те же статьи, что показывает страница
        серии этой версии: иначе английская серия обещает части, которых у неё
        нет.
        """
        stmt = (
            select(func.count())
            .select_from(Post)
            .where(
                Post.series_id == series_id,
                Post.status == PostStatus.PUBLISHED,
                Post.published_at <= datetime.now(UTC),
                self.in_locale(locale),
            )
        )
        return (await self._session.scalar(stmt)) or 0
