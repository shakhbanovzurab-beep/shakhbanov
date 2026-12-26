"""Модерация комментариев: лимит длины и подсчёт сохранённых реплик."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.comments.models import Comment

LIMIT = settings.comment_max_chars


async def comments_count(session: AsyncSession) -> int:
    return (await session.scalar(select(func.count()).select_from(Comment))) or 0
