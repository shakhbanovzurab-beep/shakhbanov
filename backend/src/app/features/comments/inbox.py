"""Раздел «Комментарии» в кабинете: свои реплики и что с ними стало.

Отдельный модуль, а не метод в сервисе обсуждения. `CommentService` отвечает
за дерево под материалом: кто кому ответил, что видно читателям, что ждёт
модератора. Здесь другой вопрос и другой предикат — «что написал я», — и
общего у них ровно одна таблица.

Показываются все свои реплики, включая ждущие модерации и отклонённые.
Молчать о них значило бы делать вид, что текста не было: со стороны
исчезнувшая реплика неотличима от потери данных сайтом.
"""

from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, noload

from app.core.pagination import Cursor, CursorPage
from app.features.comments.models import Comment
from app.features.comments.schemas import MyComment
from app.features.comments.service.rules import EDIT_WINDOW
from app.features.posts.models import Post, PostTranslation
from app.shared.enums import Locale, ModerationStatus, PostStatus

DEFAULT_PAGE: Final = 20
MAX_PAGE: Final = 50

# Псевдоним для подсчёта ответов на свой же комментарий: без него соединение
# таблицы с самой собой не выразить.
Reply = aliased(Comment)


# Внешние соединения делают три средних поля необязательными, но SQLAlchemy
# типизирует их как обязательные — отсюда `Any` вместо точного кортежа.
type InboxRow = Row[Any]


def to_view(row: InboxRow) -> MyComment:
    """Строка выборки в строку кабинета."""
    comment, title, slug, post_status, replies = row
    available = post_status == PostStatus.PUBLISHED
    return MyComment(
        id=comment.id,
        body_md=comment.body_md,
        body_html=comment.body_html,
        status=comment.status,
        created_at=comment.created_at,
        ups=comment.ups,
        downs=comment.downs,
        replies_count=replies,
        can_edit=datetime.now(UTC) < comment.created_at + EDIT_WINDOW,
        post_title=title,
        post_slug=slug,
        # Материал мог уйти в архив или в черновики уже после того, как под
        # ним поговорили. Ссылка на него в этом случае ведёт на 404, и честнее
        # сказать об этом здесь, чем показать читателю пустую страницу.
        post_available=available,
        url=f"/blog/{slug}#comment-{comment.id}" if slug and available else None,
    )


class CommentInbox:
    """Свои комментарии вместе с материалом, к которому они оставлены."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_for_author(
        self,
        user_id: UUID,
        locale: Locale,
        *,
        limit: int = DEFAULT_PAGE,
        cursor: str | None = None,
        status: ModerationStatus | None = None,
    ) -> CursorPage[MyComment]:
        """Страница своих реплик, свежие сверху.

        Курсор, а не смещение: список растёт сверху с каждой новой репликой, и
        на второй странице со смещением читатель увидел бы часть первой заново.

        Материал подтягивается тем же запросом. Обращение к `comment.post` в
        цикле было бы ленивой загрузкой, а в асинхронной сессии она не работает
        вовсе и роняет раздел целиком.
        """
        stmt = (
            select(
                Comment,
                PostTranslation.title,
                PostTranslation.slug,
                Post.status,
                func.count(Reply.id).label("replies"),
            )
            .outerjoin(Post, Post.id == Comment.post_id)
            .outerjoin(
                PostTranslation,
                (PostTranslation.post_id == Post.id) & (PostTranslation.locale == locale),
            )
            .outerjoin(
                Reply,
                (Reply.parent_id == Comment.id) & (Reply.status == ModerationStatus.APPROVED),
            )
            # Свои реплики — из обсуждений этой версии сайта: заголовок и адрес
            # берутся у версии, под которой реплика написана.
            .where(Comment.author_id == user_id, Comment.locale == locale)
            .group_by(Comment.id, PostTranslation.title, PostTranslation.slug, Post.status)
            # Автор здесь не нужен: он и есть тот, кто смотрит. А связь
            # объявлена `lazy="joined"` — и без запрета её соединение попадало
            # бы в запрос со счётчиком, требуя всю таблицу пользователей в
            # GROUP BY.
            .options(noload(Comment.author))
        )
        if status is not None:
            stmt = stmt.where(Comment.status == status)
        if cursor:
            position = Cursor.decode(cursor)
            stmt = stmt.where(position.before(Comment.created_at, Comment.id))

        rows = list(
            (
                await self._session.execute(
                    stmt.order_by(Comment.created_at.desc(), Comment.id.desc()).limit(limit + 1),
                )
            ).all(),
        )
        has_more = len(rows) > limit
        rows = rows[:limit]

        last = rows[-1][0] if rows else None
        return CursorPage(
            items=[to_view(row) for row in rows],
            next_cursor=(
                Cursor(created_at=last.created_at, item_id=last.id).encode()
                if has_more and last is not None
                else None
            ),
        )
