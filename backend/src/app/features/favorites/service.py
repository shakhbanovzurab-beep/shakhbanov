"""Избранные материалы читателя."""

from collections.abc import Sequence
from typing import Final
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.errors import NotFoundError
from app.core.pagination import Cursor, CursorPage
from app.features.favorites.models import Favorite
from app.features.favorites.schemas import FavoriteItem
from app.features.posts.models import Post
from app.features.posts.service import PostService
from app.shared.enums import Locale

DEFAULT_PAGE: Final = 24
MAX_PAGE: Final = 60

# Сколько материалов можно спросить одним запросом о состоянии кнопки.
# Страница показывает десятки карточек; сотня — с запасом на любую ленту.
MAX_STATE_IDS: Final = 100


class FavoriteService:
    """Добавление, удаление и список избранного."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._post_service = PostService(session)

    async def add(self, user_id: UUID, post_id: UUID) -> bool:
        """Сохраняет материал; возвращает False, если он уже был сохранён.

        Вставка идемпотентна на стороне базы. Прежде она шла в два шага —
        «посмотреть, есть ли» и «добавить», — и два одновременных нажатия на
        сердечко (а их делают именно так: дважды, не дождавшись ответа)
        встречались между шагами и роняли второй запрос ошибкой уникальности.
        """
        post = await self._session.get(Post, post_id)
        if post is None or not post.is_public:
            raise NotFoundError("Материал не найден")

        result = await self._session.execute(
            pg_insert(Favorite)
            .values(user_id=user_id, post_id=post_id)
            .on_conflict_do_nothing(index_elements=[Favorite.user_id, Favorite.post_id])
            .returning(Favorite.post_id),
        )
        await self._session.commit()
        return result.scalar_one_or_none() is not None

    async def remove(self, user_id: UUID, post_id: UUID) -> bool:
        """Убирает материал из избранного. Идемпотентно.

        Проверки существования материала здесь нет намеренно: снять с себя
        запись читатель вправе и тогда, когда материал уже удалён, — иначе
        запись о несуществующем материале осталась бы у него навсегда.
        """
        result = await self._session.execute(
            delete(Favorite).where(Favorite.user_id == user_id, Favorite.post_id == post_id),
        )
        await self._session.commit()
        return affected_rows(result) > 0

    async def remove_many(self, user_id: UUID, post_ids: list[UUID]) -> int:
        """Убирает несколько записей разом; чужие не трогает."""
        if not post_ids:
            return 0
        result = await self._session.execute(
            delete(Favorite).where(
                Favorite.user_id == user_id,
                Favorite.post_id.in_(post_ids),
            ),
        )
        await self._session.commit()
        return affected_rows(result)

    async def is_favorite(self, user_id: UUID, post_id: UUID) -> bool:
        """Сохранён ли материал этим читателем."""
        return await self._session.get(Favorite, (user_id, post_id)) is not None

    async def saved_among(self, user_id: UUID, post_ids: Sequence[UUID]) -> list[UUID]:
        """Какие из перечисленных материалов сохранены. Один запрос на страницу."""
        if not post_ids:
            return []
        rows = await self._session.scalars(
            select(Favorite.post_id).where(
                Favorite.user_id == user_id,
                Favorite.post_id.in_(list(post_ids)[:MAX_STATE_IDS]),
            ),
        )
        return list(rows.all())

    async def count(self, user_id: UUID) -> int:
        """Сколько всего в избранном."""
        return (
            await self._session.scalar(
                select(func.count()).select_from(Favorite).where(Favorite.user_id == user_id),
            )
        ) or 0

    async def list_items(
        self,
        user_id: UUID,
        locale: Locale,
        *,
        limit: int = DEFAULT_PAGE,
        cursor: str | None = None,
    ) -> CursorPage[FavoriteItem]:
        """Страница избранного, свежие сохранения сверху.

        Карточки собираются одним запросом на страницу, а не запросом на
        запись. Записи, чей материал больше не публикуется, остаются в списке
        без карточки — их видно и их можно убрать, а не гадать, почему
        карточек меньше, чем сказано в счётчике.
        """
        stmt = select(Favorite).where(Favorite.user_id == user_id)
        if cursor:
            position = Cursor.decode(cursor)
            stmt = stmt.where(
                position.before(Favorite.created_at, Favorite.post_id),
            )
        rows = list(
            (
                await self._session.scalars(
                    stmt.order_by(
                        Favorite.created_at.desc(),
                        Favorite.post_id.desc(),
                    ).limit(limit + 1),
                )
            ).all(),
        )
        has_more = len(rows) > limit
        rows = rows[:limit]

        cards = {
            card.id: card
            for card in await self._post_service.cards_by_ids(
                [row.post_id for row in rows],
                locale,
            )
        }
        items = [
            FavoriteItem(
                post_id=row.post_id,
                added_at=row.created_at,
                post=cards.get(row.post_id),
            )
            for row in rows
        ]
        next_cursor = (
            Cursor(created_at=rows[-1].created_at, item_id=rows[-1].post_id).encode()
            if has_more and rows
            else None
        )
        return CursorPage(items=items, next_cursor=next_cursor)
