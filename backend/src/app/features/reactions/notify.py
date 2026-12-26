"""Извещение автора материала о реакции читателя.

Отдельно от `ReactionService` по тому же правилу, что и в обсуждении:
отказ извещения не отменяет поставленную реакцию, и ни один сбой записи
уведомления выше этого модуля не поднимается.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.features.notifications.service import NotificationService
from app.features.posts.models import Post
from app.features.users.models import User
from app.shared.enums import NotificationKind

log = get_logger(__name__)


async def announce_reaction(session: AsyncSession, post: Post, reader_id: UUID, emoji: str) -> None:
    """Сообщает автору, что на его материал отреагировали.

    Один звонок на читателя и материал навсегда: второй смайл того же
    человека, снятая и поставленная заново реакция — не новость. Свою
    реакцию на свой материал автор не получает. Тумблер — тот же, что у
    голосов за реплику: для читателя это одно и то же «мне ответили смайлом».
    """
    if post.author_id == reader_id:
        return
    author = await session.get(User, post.author_id)
    if author is None or not author.is_active:
        return
    if author.settings is not None and not author.settings.reply_notifications:
        return
    try:
        await NotificationService(session).notify(
            author.id,
            NotificationKind.POST_REACTION,
            actor_id=reader_id,
            post_id=post.id,
            payload={"excerpt": emoji},
            dedupe_key=f"reaction:{post.id}:{reader_id}",
        )
    except Exception as exc:  # noqa: BLE001 — извещение не должно отменять реакцию
        log.warning(
            "notify_failed", kind=NotificationKind.POST_REACTION.value, error=type(exc).__name__
        )
