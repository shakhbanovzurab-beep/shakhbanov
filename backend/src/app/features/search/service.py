"""Поиск по материалам: полнотекстовый на стороне PostgreSQL."""

from datetime import UTC, datetime

from sqlalchemy import Float, and_, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.features.posts.models import Post, PostTranslation
from app.features.posts.service import PostService
from app.features.search.schemas import PaletteAction, PaletteResponse, SearchHit, SearchResponse
from app.features.taxonomy.models import Category
from app.shared.content import excerpt
from app.shared.enums import Locale, PostStatus
from app.shared.fulltext import search_config

SNIPPET_CHARS = 220
PALETTE_LIMIT = 6

class SearchService:
    """Полнотекстовый поиск с ранжированием средствами PostgreSQL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._posts = PostService(session)

    async def search(self, query: str, locale: Locale, limit: int = 20) -> SearchResponse:
        """Ищет материалы и возвращает их с фрагментом и оценкой."""
        cleaned = query.strip()
        if not cleaned:
            return SearchResponse(query=query, total=0, hits=[])

        # Запрос разбирается тем же словарём, каким собран хранимый вектор
        # строки, — иначе основы слов не совпадут и поиск промолчит.
        ts_query = func.websearch_to_tsquery(search_config(locale), cleaned)
        vector = PostTranslation.search_vector
        rank = cast(func.ts_rank(vector, ts_query), Float)

        stmt = (
            select(Post, PostTranslation, rank.label("rank"))
            .join(
                PostTranslation,
                and_(
                    PostTranslation.post_id == Post.id,
                    PostTranslation.locale == locale,
                ),
            )
            .where(
                Post.status == PostStatus.PUBLISHED,
                # Тот же предикат публикации, что и во всех остальных
                # читающих путях. Без даты поиск считал публичным материал,
                # запланированный на будущее: три места в коде понимали слово
                # «опубликован» по-разному, и именно так утекает эмбарго.
                Post.published_at <= datetime.now(UTC),
                vector.op("@@")(ts_query),
            )
            # Тело материала отложено, а сниппет берётся из него, когда лид
            # пуст: отсрочка снимается явно, иначе обращение к полю стало бы
            # ленивой загрузкой — а в асинхронной сессии она не работает вовсе.
            .options(undefer(PostTranslation.body_md))
            .order_by(rank.desc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).unique().all()

        hits = [
            SearchHit(
                post=self._posts.to_card(post, locale),
                snippet=excerpt(translation.lead or translation.body_md, SNIPPET_CHARS),
                score=round(float(score), 4),
            )
            for post, translation, score in rows
        ]
        return SearchResponse(query=cleaned, total=len(hits), hits=hits)

    async def palette(self, query: str, locale: Locale) -> PaletteResponse:
        """Ответ командной палитры: материалы, разделы и действия."""
        actions = [
            PaletteAction(key="toggle_theme", label="Переключить тему", hint="Тема"),
            PaletteAction(key="open_search", label="Открыть поиск", hint="⌘K"),
            PaletteAction(key="go_favorites", label="Избранное", hint="Кабинет"),
            PaletteAction(key="ask_leo", label="Спросить Leo", hint="Агент"),
        ]
        cleaned = query.strip()
        if not cleaned:
            return PaletteResponse(actions=actions)

        found = await self.search(cleaned, locale, limit=PALETTE_LIMIT)
        pattern = f"%{cleaned}%"
        categories = (
            await self._session.scalars(
                select(Category)
                .where(Category.name_ru.ilike(pattern) | Category.name_en.ilike(pattern))
                .limit(PALETTE_LIMIT),
            )
        ).all()

        return PaletteResponse(
            posts=[hit.post for hit in found.hits],
            categories=[
                {
                    "slug": c.slug,
                    "name": c.name_en if locale == Locale.EN else c.name_ru,
                }
                for c in categories
            ],
            actions=[
                action
                for action in actions
                if cleaned.lower() in action.label.lower()
            ]
            or actions,
        )
