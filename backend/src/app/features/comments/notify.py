"""Кого и о чём извещает обсуждение.

Модуль отделён от `CommentService` намеренно. Сервис отвечает за дерево
обсуждения и премодерацию; извещения — это другой разговор с другим адресатом,
и они обязаны быть такими, чтобы их отказ не отменял уже опубликованную
реплику. Здесь всё написано под это правило: ни один сбой почты и ни один сбой
записи уведомления не поднимается выше.

Извещение уходит **только о видимом**. Реплика, застрявшая в премодерации, для
адресата не существует: письмо о ней увело бы его на страницу, где ничего нет.
Поэтому оба входа — публикация и решение модератора — ведут в одну функцию, а
идемпотентность обеспечивает ключ разового события: одна реплика извещает
адресата ровно один раз, сколько бы раз её ни одобряли заново.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.core.mail import deliver
from app.features.comments.models import Comment
from app.features.notifications.service import NotificationService, excerpt_of
from app.features.posts.models import PostTranslation
from app.features.users.emails import reply_letter
from app.features.users.models import User
from app.shared.enums import ModerationStatus, NotificationKind
from app.shared.paths import article_path

log = get_logger(__name__)

# Сколько знаков текста реплики уходит в письмо. Целиком — значит превратить
# извещение в способ прочитать обсуждение, не заходя на сайт.
LETTER_EXCERPT_CHARS = 400


async def announce_reply(session: AsyncSession, comment: Comment) -> None:
    """Извещает автора комментария о том, что ему ответили.

    Ничего не делает, когда извещать некого: у реплики нет родителя, родитель
    гостевой, отвечает сам себе или реплика ещё не видна читателям.
    """
    recipient = await _reply_recipient(session, comment)
    if recipient is None:
        return

    prefs = recipient.settings
    actor = await session.get(User, comment.author_id) if comment.author_id else None
    actor_name = actor.display_name if actor else (comment.guest_name or "Гость")

    wants_badge = prefs is None or prefs.reply_notifications
    created = wants_badge and await _safe_notify(
        session,
        recipient.id,
        NotificationKind.COMMENT_REPLY,
        actor_id=comment.author_id,
        post_id=comment.post_id,
        comment_id=comment.id,
        payload={"excerpt": excerpt_of(comment.body_md)},
        dedupe_key=f"reply:{comment.id}",
    )

    # Письмо уходит только вместе с первым появлением уведомления: повторное
    # одобрение той же реплики не должно писать адресату второй раз. Если
    # колокольчик выключен, а письма оставлены, отправку решает своя проверка.
    if prefs is not None and not prefs.reply_emails:
        return
    if wants_badge and not created:
        return
    await _send_reply_letter(session, recipient, comment, actor_name)


async def _reply_recipient(session: AsyncSession, comment: Comment) -> User | None:
    """Кому адресована реплика — или None, если извещать некого."""
    if comment.parent_id is None or comment.status != ModerationStatus.APPROVED:
        return None
    parent = await session.get(Comment, comment.parent_id)
    if parent is None or parent.author_id is None or parent.author_id == comment.author_id:
        return None
    recipient = await session.get(User, parent.author_id)
    if recipient is None or not recipient.is_active:
        return None
    return recipient


async def announce_vote(session: AsyncSession, comment: Comment, voter_id: UUID) -> None:
    """Извещает автора комментария о голосе «за».

    Голос «против» не извещает никого намеренно: сообщение «вас минуснули»
    ничего не даёт автору и делает обсуждение неприятнее, чем оно есть.
    """
    if comment.author_id is None or comment.author_id == voter_id:
        return
    recipient = await session.get(User, comment.author_id)
    if recipient is None or not recipient.is_active:
        return
    prefs = recipient.settings
    if prefs is not None and not prefs.reply_notifications:
        return
    await _safe_notify(
        session,
        recipient.id,
        NotificationKind.COMMENT_LIKE,
        actor_id=voter_id,
        post_id=comment.post_id,
        comment_id=comment.id,
        # Один голос — одно уведомление навсегда: снятый и поставленный заново
        # голос не должен звонить второй раз.
        dedupe_key=f"like:{comment.id}:{voter_id}",
    )


async def announce_decision(session: AsyncSession, comment: Comment) -> None:
    """Извещает автора о решении модератора по его комментарию.

    Без этого отклонённая реплика просто исчезала со страницы: автор видел,
    что текста нет, и не знал ни что произошло, ни почему. Со стороны это
    неотличимо от потери данных сайтом.
    """
    if comment.author_id is None:
        return
    await _safe_notify(
        session,
        comment.author_id,
        NotificationKind.COMMENT_STATUS,
        post_id=comment.post_id,
        # Ссылки на саму реплику нет: отклонённой на странице не существует, и
        # вести к ней значило бы вести в пустоту.
        payload={"excerpt": excerpt_of(comment.body_md), "status": comment.status.value},
        dedupe_key=f"status:{comment.id}:{comment.status.value}",
    )


async def _safe_notify(
    session: AsyncSession,
    user_id: UUID,
    kind: NotificationKind,
    *,
    actor_id: UUID | None = None,
    post_id: UUID | None = None,
    comment_id: UUID | None = None,
    payload: dict[str, object] | None = None,
    dedupe_key: str | None = None,
) -> bool:
    """Записывает уведомление; сбой записи не отменяет уже сделанного."""
    try:
        return await NotificationService(session).notify(
            user_id,
            kind,
            actor_id=actor_id,
            post_id=post_id,
            comment_id=comment_id,
            payload=payload,
            dedupe_key=dedupe_key,
        )
    except Exception as exc:  # noqa: BLE001 — извещение не должно ронять обсуждение
        log.warning("notify_failed", kind=kind.value, error=type(exc).__name__)
        return False


async def _send_reply_letter(
    session: AsyncSession,
    recipient: User,
    comment: Comment,
    actor_name: str,
) -> None:
    """Отправляет письмо об ответе на языке адресата.

    Ссылка и заголовок — версии, под которой идёт обсуждение: комментарии
    принадлежат языковой версии, и ответ живёт там же, где реплика. Версии
    больше нет — письма нет: ссылка на другой язык увела бы не в тот разговор.
    """
    row = (
        await session.execute(
            select(PostTranslation.slug, PostTranslation.title)
            .where(
                PostTranslation.post_id == comment.post_id,
                PostTranslation.locale == comment.locale,
            )
            .limit(1),
        )
    ).first()
    if row is None:
        return
    slug, title = row

    letter = reply_letter(
        recipient.locale,
        actor=actor_name,
        post_title=title,
        excerpt=excerpt_of(comment.body_md, LETTER_EXCERPT_CHARS),
        url=f"{settings.site_url}{article_path(comment.locale, slug)}#comment-{comment.id}",
    )
    await deliver(
        to=recipient.email,
        subject=letter.subject,
        text=letter.text,
        html=letter.html,
    )


__all__ = ["announce_decision", "announce_reply", "announce_vote"]
