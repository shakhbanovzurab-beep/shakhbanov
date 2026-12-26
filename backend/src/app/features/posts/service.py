"""Бизнес-логика материалов: сборка карточек, деталей и прогресса чтения."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.features.audio.reading import audio_for
from app.features.posts.models import Post, ReadingProgress
from app.features.posts.repository import PostRepository
from app.features.posts.schemas import (
    ContinueReadingItem,
    PostCard,
    PostDetail,
    PostListFilters,
    PostStatsRead,
    ReadingProgressWrite,
)
from app.features.posts.views import PostViews
from app.shared.enums import Locale

_COMPLETION_THRESHOLD = 0.9
_RELATED_LIMIT = 4


class PostService(PostViews):
    """Публичные операции над материалами: выдачи, страница статьи, прогресс чтения."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = PostRepository(session)

    # --- Публичные операции ---

    async def list_posts(
        self,
        filters: PostListFilters,
        locale: Locale,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[PostCard], int]:
        """Страница материалов под фильтры списка."""
        posts, total = await self._repo.list_published(filters, locale, limit=limit, offset=offset)
        return self.cards(posts, locale), total

    async def get_detail(self, slug: str, locale: Locale) -> PostDetail:
        """Страница статьи; NotFoundError, если материал скрыт или нет версии на языке."""
        post = await self._repo.get_by_slug(slug, locale=locale)
        if post is None or post.translation(locale) is None:
            raise NotFoundError(f"Материал «{slug}» не найден")
        series_total = (
            await self._repo.count_in_series(post.series_id, locale) if post.series_id else None
        )
        # Озвучка принадлежит языковой версии, а не материалу: тексты разные,
        # голоса разные, длительность своя. Спрашивается она о той версии,
        # которую читатель сейчас видит.
        shown = self._version(post, locale)
        return self.to_detail(
            post,
            locale,
            series_total=series_total,
            audio=await audio_for(self._session, shown.id),
        )

    async def stats(self, slug: str) -> PostStatsRead:
        """Актуальные счётчики материала.

        Страница статьи отдаётся из кэша, поэтому число просмотров в ней
        отстаёт. Отдельная ручка возвращает только счётчики — тянуть ради
        них весь текст статьи заново было бы расточительно.
        """
        post = await self._repo.get_by_slug(slug)
        if post is None:
            raise NotFoundError(f"Материал «{slug}» не найден")
        return (
            PostStatsRead.model_validate(post.stats) if post.stats is not None else PostStatsRead()
        )

    async def cards_by_ids(self, post_ids: Sequence[UUID], locale: Locale) -> list[PostCard]:
        """Карточки в порядке переданных идентификаторов — для выдачи RecSys."""
        posts = await self._repo.list_by_ids(post_ids, locale)
        return self.cards(posts, locale)

    async def series_neighbours(self, slug: str, locale: Locale) -> list[PostCard]:
        """Другие материалы той же серии на языке читателя."""
        post = await self._repo.get_by_slug(slug, locale=locale)
        if post is None or post.translation(locale) is None:
            raise NotFoundError(f"Материал «{slug}» не найден")
        return self.cards(await self._repo.list_series_neighbours(post, locale), locale)

    async def related(
        self,
        slug: str,
        locale: Locale,
        limit: int = _RELATED_LIMIT,
    ) -> list[PostCard]:
        """Похожие материалы: одинаковая выдача для читателя и краулера."""
        post = await self._repo.get_by_slug(slug, locale=locale)
        if post is None or post.translation(locale) is None:
            raise NotFoundError(f"Материал «{slug}» не найден")
        return self.cards(await self._repo.list_related(post, limit, locale), locale)

    async def current_slug(self, slug: str, locale: Locale = Locale.RU) -> str:
        """Действующий адрес материала, живущего сейчас по другому слагу."""
        current = await self._repo.resolve_historical_slug(slug, locale)
        if current is None:
            raise NotFoundError(f"Адрес «{slug}» не найден")
        return current

    async def save_progress(
        self,
        user_id: UUID,
        post_id: UUID,
        payload: ReadingProgressWrite,
    ) -> ReadingProgress:
        """Обновляет прогресс чтения, не позволяя счётчикам уменьшаться.

        Новая запись создаётся сразу с полученными значениями: python-side
        defaults применяются лишь при INSERT, поэтому полагаться на них
        до сохранения нельзя.
        """
        progress = await self._repo.get_progress(user_id, post_id)
        if progress is None:
            progress = ReadingProgress(
                user_id=user_id,
                post_id=post_id,
                percent=payload.percent,
                max_scroll_depth=payload.scroll_depth,
                seconds_spent=payload.seconds_spent,
                anchor=payload.anchor,
                segment=payload.segment,
            )
            self._session.add(progress)
        else:
            # Якорь идёт за глубиной, а не за последним отчётом: читатель,
            # вернувшийся к началу за формулой и закрывший вкладку, продолжит
            # с того места, до которого дочитал, а не с того, куда отлистал.
            if payload.anchor is not None and payload.percent >= progress.percent:
                progress.anchor = payload.anchor
            # Номер предложения идёт от последнего отчёта, а не от наибольшего
            # за всё время: у чтения и слушания это одна точка, и перемотка
            # назад в озвучке — такое же осознанное действие, как возврат к
            # предыдущему разделу. Максимум по нему означал бы, что вернуться
            # к началу главы нельзя: следующий же отчёт вернул бы к концу.
            if payload.segment is not None:
                progress.segment = payload.segment
            progress.percent = max(progress.percent, payload.percent)
            progress.max_scroll_depth = max(progress.max_scroll_depth, payload.scroll_depth)
            progress.seconds_spent += payload.seconds_spent

        if progress.percent >= _COMPLETION_THRESHOLD and progress.completed_at is None:
            progress.completed_at = datetime.now(UTC)

        await self._session.commit()
        return progress

    async def continue_reading(
        self,
        user_id: UUID,
        locale: Locale,
        limit: int = 3,
    ) -> list[ContinueReadingItem]:
        """Незавершённые материалы с оценкой оставшегося времени."""
        rows = await self._repo.list_unfinished(user_id, limit)
        # Только материалы с версией на языке читателя: начатое на другом языке
        # продолжается там, где его начали, а не карточкой с чужим заголовком.
        ids = [r.post_id for r in rows]
        posts = {p.id: p for p in await self._repo.list_by_ids(ids, locale)}
        items: list[ContinueReadingItem] = []
        for row in rows:
            post = posts.get(row.post_id)
            if post is None:
                continue
            left = max(1, round(post.reading_time_minutes * (1.0 - row.percent)))
            items.append(
                ContinueReadingItem(
                    post=self.to_card(post, locale),
                    percent=row.percent,
                    minutes_left=left,
                    anchor=self._resume_anchor(post, locale, row.anchor),
                    segment=row.segment,
                ),
            )
        return items

    def _resume_anchor(self, post: Post, locale: Locale, anchor: str | None) -> str | None:
        """Якорь возврата, если он есть в оглавлении показываемой версии.

        Прогресс хранится на материал, а якоря принадлежат языковой версии:
        читатель, начавший английскую статью, на русской карточке получил бы
        ссылку на несуществующий раздел — и страница молча открылась бы сверху,
        без объяснения, почему обещанное продолжение не сработало.
        """
        if anchor is None:
            return None
        tr = self._version(post, locale)
        if not tr.toc:
            return None
        toc: list[dict[str, Any]] = json.loads(tr.toc)
        return anchor if any(item.get("anchor") == anchor for item in toc) else None
