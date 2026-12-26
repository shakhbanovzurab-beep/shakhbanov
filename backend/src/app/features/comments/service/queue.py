"""Очередь премодерации и решение модератора."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import contains_eager

from app.core.errors import NotFoundError, PermissionDeniedError
from app.features.comments.models import Comment
from app.features.comments.moderation import review
from app.features.comments.notify import announce_decision, announce_reply
from app.features.comments.schemas import ModerationItem
from app.features.comments.service.base import CommentServiceBase
from app.features.posts.models import Post, PostTranslation
from app.features.users.models import User
from app.shared.enums import ModerationStatus


class CommentModerationQueue(CommentServiceBase):
    """Очередь премодерации с подсказками проверки и решение по реплике."""

    async def moderation_queue(self, limit: int = 50) -> list[ModerationItem]:
        """Очередь премодерации с подсказками автоматической проверки."""
        rows = (
            await self._session.execute(
                select(Comment, PostTranslation)
                .join(Comment.post)
                .join(
                    PostTranslation,
                    (PostTranslation.post_id == Post.id)
                    & (PostTranslation.locale == Comment.locale),
                )
                # Материал подгружается тем же запросом. Без этого обращение к
                # `comment.post.slug` в цикле ниже было ленивой загрузкой — а в
                # асинхронной сессии ленивая загрузка не работает вовсе и
                # роняет очередь премодерации целиком.
                .options(contains_eager(Comment.post))
                .where(Comment.status.in_([ModerationStatus.PENDING, ModerationStatus.SPAM]))
                .order_by(Comment.created_at.desc())
                .limit(limit),
            )
        ).all()

        items: list[ModerationItem] = []
        for comment, translation in rows:
            name = comment.display_name
            initials = "".join(part[0].upper() for part in name.split()[:2]) or "?"
            verdict = review(comment.body_md)
            items.append(
                ModerationItem(
                    id=comment.id,
                    author_name=name,
                    author_initials=initials,
                    post_title=translation.title,
                    post_slug=comment.post.slug if comment.post else "",
                    body_md=comment.body_md,
                    created_at=comment.created_at,
                    status=comment.status,
                    ai_spam_score=comment.ai_spam_score,
                    ai_toxicity_score=comment.ai_toxicity_score,
                    ai_verdict=comment.ai_verdict,
                    flag_label=verdict.flag_label,
                ),
            )
        return items

    async def moderate(
        self,
        comment_id: UUID,
        status: ModerationStatus,
        moderator: User,
    ) -> Comment:
        """Решение модератора по комментарию."""
        if not moderator.is_editor:
            raise PermissionDeniedError("Модерация доступна редактору или администратору")
        comment = await self._session.get(Comment, comment_id)
        if comment is None:
            raise NotFoundError("Комментарий не найден")

        comment.status = status
        comment.moderated_by_id = moderator.id
        comment.moderated_at = datetime.now(UTC)
        await self._session.commit()

        if status == ModerationStatus.APPROVED:
            # Реплика стала видимой только сейчас — значит и адресату о ней
            # говорить надо сейчас. Ключ разового события не даст сказать
            # дважды, сколько бы раз комментарий ни переодобряли.
            await announce_reply(self._session, comment)
        else:
            await announce_decision(self._session, comment)
        return comment
