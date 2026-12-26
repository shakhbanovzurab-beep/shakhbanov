"""Эмодзи-реакции на материалы."""

from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.features.posts.models import Post
from app.features.reactions.models import Reaction
from app.features.reactions.notify import announce_reaction

# Базовый набор совпадает с черновиком статьи; читатель может добавить свой.
DEFAULT_EMOJI: tuple[str, ...] = ("🔥", "🤯", "👏", "🤔", "❤️")
MAX_EMOJI_LENGTH = 8


class ReactionService:
    """Реакции читателя: сколько угодно разных, каждая по одной."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _validate(emoji: str) -> str:
        """Проверяет, что это эмодзи, а не текст.

        Опираться на `isascii` нельзя: кириллица тоже не ASCII. Надёжный
        признак — в эмодзи нет буквенно-цифровых символов ни одного алфавита.
        """
        cleaned = emoji.strip()
        if not cleaned or len(cleaned) > MAX_EMOJI_LENGTH:
            raise ConflictError("Реакция должна быть эмодзи", code="invalid_emoji")
        if any(char.isalnum() or char.isspace() for char in cleaned):
            raise ConflictError("Реакция должна быть эмодзи", code="invalid_emoji")
        return cleaned

    async def toggle(self, user_id: UUID, post_id: UUID, emoji: str) -> list[str]:
        """Ставит эту реакцию или снимает её при повторном нажатии.

        Соседние реакции читателя нажатие не трогает: они независимы. Раньше
        новая реакция подменяла прежнюю, и выбрать «огонь» и «сердце» разом
        было нельзя — приходилось решать, что из двух важнее.

        Возвращает все реакции читателя после нажатия — интерфейсу нужно
        именно это состояние, а не одна изменённая строка.
        """
        cleaned = self._validate(emoji)
        post = await self._session.get(Post, post_id)
        if post is None or not post.is_public:
            raise NotFoundError("Материал не найден")

        existing = await self._session.scalar(
            select(Reaction).where(
                Reaction.post_id == post_id,
                Reaction.user_id == user_id,
                Reaction.emoji == cleaned,
            ),
        )
        if existing is None:
            self._session.add(Reaction(post_id=post_id, user_id=user_id, emoji=cleaned))
        else:
            await self._session.delete(existing)

        await self._session.commit()
        if existing is None:
            await announce_reaction(self._session, post, user_id, cleaned)
        return await self.my_reactions(user_id, post_id)

    async def counts(self, post_id: UUID) -> dict[str, int]:
        """Сколько каких реакций у материала."""
        rows = (
            await self._session.execute(
                select(Reaction.emoji, func.count())
                .where(Reaction.post_id == post_id)
                .group_by(Reaction.emoji)
                .order_by(func.count().desc()),
            )
        ).all()
        return {row[0]: row[1] for row in rows}

    async def my_reactions(self, user_id: UUID, post_id: UUID) -> list[str]:
        """Какие реакции поставил этот читатель."""
        rows = await self._session.scalars(
            select(Reaction.emoji)
            .where(Reaction.post_id == post_id, Reaction.user_id == user_id)
            .order_by(Reaction.created_at),
        )
        return list(rows)

    async def clear(self, user_id: UUID, post_id: UUID) -> None:
        """Снимает все реакции читателя на материале."""
        await self._session.execute(
            delete(Reaction).where(Reaction.post_id == post_id, Reaction.user_id == user_id),
        )
        await self._session.commit()
