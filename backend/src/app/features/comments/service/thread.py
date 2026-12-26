"""Дерево обсуждения: страница корневых веток с ответами и голоса читателя."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.features.comments.models import Comment, CommentVote
from app.features.comments.schemas import AttachmentRead, CommentAuthor, CommentRead
from app.features.comments.service.base import CommentServiceBase
from app.features.comments.service.rules import MAX_DEPTH, MAX_ROOTS_PER_PAGE, TOP_COMMENT_MIN_SCORE
from app.shared.enums import Locale, ModerationStatus, UserRole


class CommentThread(CommentServiceBase):
    """Читает дерево обсуждения под материалом."""

    @staticmethod
    def _author_view(comment: Comment) -> CommentAuthor:
        """Карточка автора комментария."""
        if comment.author is None:
            return CommentAuthor(display_name=comment.guest_name or "Гость")
        return CommentAuthor(
            id=comment.author.id,
            display_name=comment.author.display_name,
            slug=comment.author.slug,
            avatar_url=comment.author.avatar_url,
            is_blog_author=comment.author.role in {UserRole.AUTHOR, UserRole.ADMIN},
        )

    def _to_read(
        self,
        comment: Comment,
        votes: dict[UUID, int],
        viewer_id: UUID | None = None,
    ) -> CommentRead:
        """Одна ветка без потомков."""
        is_mine = viewer_id is not None and comment.author_id == viewer_id
        return CommentRead(
            id=comment.id,
            author=self._author_view(comment),
            body_html=comment.body_html,
            created_at=comment.created_at,
            depth=comment.depth,
            ups=comment.ups,
            downs=comment.downs,
            my_vote=votes.get(comment.id, 0),
            is_top=comment.ups >= TOP_COMMENT_MIN_SCORE,
            is_mine=is_mine,
            can_edit=is_mine and datetime.now(UTC) < self._editable_until(comment),
            attachments=[
                AttachmentRead(
                    id=a.id,
                    file_name=a.file_name,
                    file_size=a.file_size,
                    content_type=a.content_type,
                    url=f"{settings.s3_public_base_url}/{a.storage_key}",
                )
                for a in comment.attachments
            ],
        )

    async def _my_votes(self, user_id: UUID | None, comment_ids: list[UUID]) -> dict[UUID, int]:
        """Голоса текущего пользователя по показанным комментариям."""
        if user_id is None or not comment_ids:
            return {}
        rows = (
            await self._session.execute(
                select(CommentVote.comment_id, CommentVote.value).where(
                    CommentVote.user_id == user_id,
                    CommentVote.comment_id.in_(comment_ids),
                ),
            )
        ).all()
        return {row[0]: row[1] for row in rows}

    async def tree(
        self,
        post_id: UUID,
        user_id: UUID | None = None,
        *,
        locale: Locale = Locale.RU,
        limit: int = MAX_ROOTS_PER_PAGE,
        offset: int = 0,
    ) -> tuple[list[CommentRead], int]:
        """Страница корневых веток обсуждения вместе с их ответами.

        Выборка идёт в два запроса: сначала страница корней, затем все ответы
        именно этих корней. Так объём ответа зависит от размера страницы, а не
        от того, насколько удачной оказалась статья.
        """
        approved: tuple[ColumnElement[bool], ...] = (
            Comment.post_id == post_id,
            Comment.locale == locale,
            Comment.status == ModerationStatus.APPROVED,
        )
        total = (
            await self._session.scalar(
                select(func.count())
                .select_from(Comment)
                .where(*approved, Comment.parent_id.is_(None)),
            )
        ) or 0
        roots = (
            (
                await self._session.scalars(
                    select(Comment)
                    .where(*approved, Comment.parent_id.is_(None))
                    .options(selectinload(Comment.attachments))
                    .order_by(Comment.ups.desc(), Comment.created_at)
                    .limit(limit)
                    .offset(offset),
                )
            )
            .unique()
            .all()
        )
        if not roots:
            return [], total

        rows = list(roots)
        rows.extend(await self._descendants([row.id for row in roots], approved))

        votes = await self._my_votes(user_id, [row.id for row in rows])
        views = {row.id: self._to_read(row, votes, user_id) for row in rows}
        tops: list[CommentRead] = []
        for row in rows:
            view = views[row.id]
            parent = views.get(row.parent_id) if row.parent_id else None
            if parent is None:
                tops.append(view)
            else:
                parent.replies.append(view)
        return tops, total

    async def _descendants(
        self,
        root_ids: list[UUID],
        approved: tuple[ColumnElement[bool], ...],
    ) -> list[Comment]:
        """Все ответы указанных корней — обходом по уровням, до предельной глубины.

        Уровней не больше `MAX_DEPTH`, поэтому цикл ограничен по построению, а
        каждый его шаг — один запрос с `IN`.
        """
        collected: list[Comment] = []
        frontier = root_ids
        for _ in range(MAX_DEPTH):
            if not frontier:
                break
            level = (
                (
                    await self._session.scalars(
                        select(Comment)
                        .where(*approved, Comment.parent_id.in_(frontier))
                        .options(selectinload(Comment.attachments))
                        .order_by(Comment.ups.desc(), Comment.created_at),
                    )
                )
                .unique()
                .all()
            )
            collected.extend(level)
            frontier = [row.id for row in level]
        return collected

    async def count_approved(self, post_id: UUID, locale: Locale = Locale.RU) -> int:
        """Число видимых комментариев под версией материала."""
        return (
            await self._session.scalar(
                select(func.count())
                .select_from(Comment)
                .where(
                    Comment.post_id == post_id,
                    Comment.locale == locale,
                    Comment.status == ModerationStatus.APPROVED,
                ),
            )
        ) or 0
