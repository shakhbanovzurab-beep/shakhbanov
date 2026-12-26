"""Основа сервиса комментариев: сессия запроса и помощники, нужные нескольким подфичам."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.comments.models import Comment
from app.features.comments.service.rules import EDIT_WINDOW


class CommentServiceBase:
    """Сессия запроса и общие помощники подфич обсуждения."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _editable_until(comment: Comment) -> datetime:
        """Момент, после которого править комментарий уже нельзя."""
        return comment.created_at + EDIT_WINDOW
