"""Голоса за реплики: один читатель — один голос, счётчики двигает база."""

from uuid import UUID

from sqlalchemy import update

from app.core.errors import NotFoundError
from app.features.comments.models import Comment, CommentVote
from app.features.comments.notify import announce_vote
from app.features.comments.schemas import VoteResult
from app.features.comments.service.base import CommentServiceBase
from app.features.comments.service.rules import vote_deltas


class CommentVoting(CommentServiceBase):
    """Ставит, меняет и снимает голос читателя."""

    async def vote(self, comment_id: UUID, user_id: UUID, value: int) -> VoteResult:
        """Ставит, меняет или снимает голос; возвращает оба счётчика.

        Плюсы и минусы живут в разных счётчиках: голос «против» прибавляется
        к своему счётчику, а не вычитается из чужих плюсов. Один читатель
        по-прежнему держит один голос — сменить его можно, удвоить нельзя.
        """
        comment = await self._session.get(Comment, comment_id)
        if comment is None or not comment.is_visible:
            raise NotFoundError("Комментарий не найден")

        existing = await self._session.get(CommentVote, (comment_id, user_id))
        previous = existing.value if existing is not None else 0
        if previous == value:
            return VoteResult(ups=comment.ups, downs=comment.downs, my_vote=previous)

        # Счётчики двигаются выражением на стороне БД, а не чтением и записью
        # в Python. Прежний код читал `ups`, прибавлял единицу и сохранял: два
        # одновременных голоса читали одно значение и записывали одно и то же,
        # то есть один из голосов терялся. От счётчика зависит и значок «топ»,
        # и сортировка «обсуждаемые», так что расхождение видно читателю.
        deltas = vote_deltas(previous, value)

        if value == 0:
            if existing is not None:
                await self._session.delete(existing)
        elif existing is None:
            self._session.add(CommentVote(comment_id=comment_id, user_id=user_id, value=value))
        else:
            existing.value = value

        await self._session.execute(
            update(Comment)
            .where(Comment.id == comment_id)
            .values(
                ups=Comment.ups + deltas["ups"],
                downs=Comment.downs + deltas["downs"],
            ),
        )
        await self._session.commit()
        await self._session.refresh(comment, ["ups", "downs"])
        if value > 0:
            await announce_vote(self._session, comment, user_id)
        return VoteResult(ups=comment.ups, downs=comment.downs, my_vote=value)
