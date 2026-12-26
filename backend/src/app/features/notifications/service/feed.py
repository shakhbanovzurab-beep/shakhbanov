"""Уведомления: лента кабинета — страница курсором и свёртка однородных событий."""

from typing import Any, Final
from uuid import UUID

from sqlalchemy import Row, select

from app.core.pagination import Cursor, CursorPage
from app.features.notifications.models import Notification
from app.features.notifications.schemas import NotificationActor, NotificationRead
from app.features.notifications.service.base import NotificationServiceBase
from app.features.posts.models import Post, PostTranslation
from app.features.users.models import User
from app.shared.enums import Locale, NotificationKind
from app.shared.paths import article_path

# Строка выборки ленты: событие, кто его совершил и материал, к которому оно
# относится. Псевдоним нужен подписи метода группировки — иначе тип строки
# пришлось бы выписывать дважды.
# Внешние соединения делают три последних поля необязательными, но SQLAlchemy
# типизирует их как обязательные — отсюда `Any` вместо точного кортежа.
type FeedRow = Row[Any]


# Сколько строк отдаётся за раз. Лента листается курсором: смещение на
# растущей сверху таблице пропускает и повторяет строки при каждой вставке.
DEFAULT_PAGE: Final = 20
MAX_PAGE: Final = 50


_TITLES: Final[dict[Locale, dict[NotificationKind, str]]] = {
    Locale.RU: {
        NotificationKind.COMMENT_REPLY: "ответил на ваш комментарий",
        NotificationKind.COMMENT_LIKE: "оценил ваш комментарий",
        NotificationKind.COMMENT_STATUS: "решение по вашему комментарию",
        NotificationKind.POST_REACTION: "отреагировал на ваш материал",
        NotificationKind.NEW_POST_IN_SERIES: "новый материал в серии",
        NotificationKind.NEW_POST: "опубликовал новую статью",
        NotificationKind.LEO_DIGEST: "дайджест по вашим сохранённым материалам",
        NotificationKind.ACCOUNT: "изменение в аккаунте",
    },
    Locale.EN: {
        NotificationKind.COMMENT_REPLY: "replied to your comment",
        NotificationKind.COMMENT_LIKE: "liked your comment",
        NotificationKind.COMMENT_STATUS: "a decision on your comment",
        NotificationKind.POST_REACTION: "reacted to your post",
        NotificationKind.NEW_POST_IN_SERIES: "a new post in a series you follow",
        NotificationKind.NEW_POST: "published a new post",
        NotificationKind.LEO_DIGEST: "the digest of your saved posts is ready",
        NotificationKind.ACCOUNT: "account update",
    },
}

# Что сворачивается в одну строку. Десять человек, оценивших одну реплику, —
# это одно событие «вашу реплику оценили», а не десять строк подряд, за
# которыми не видно ответа, ради которого читатель и открыл кабинет.
_GROUPED: Final[frozenset[NotificationKind]] = frozenset(
    {NotificationKind.COMMENT_LIKE, NotificationKind.POST_REACTION},
)


# Что ведёт на саму статью, а не на обсуждение под ней.
_WHOLE_PAGE: Final[frozenset[NotificationKind]] = frozenset(
    {
        NotificationKind.NEW_POST,
        NotificationKind.NEW_POST_IN_SERIES,
        NotificationKind.POST_REACTION,
    },
)


class NotificationFeed(NotificationServiceBase):
    """Лента уведомлений читателя."""

    async def feed(
        self,
        user_id: UUID,
        locale: Locale,
        *,
        limit: int = DEFAULT_PAGE,
        cursor: str | None = None,
        unread_only: bool = False,
    ) -> CursorPage[NotificationRead]:
        """Лента уведомлений, свежие сверху.

        Курсор, а не смещение: лента растёт сверху, и на второй странице со
        смещением читатель увидел бы часть первой заново, а часть — не увидел
        бы вовсе. Стоимость курсорной выборки одинакова на любой глубине.

        Имя действующего лица и название материала берутся соединением, а не
        снимком в `payload`. Соединение здесь важнее экономии запроса: имя
        меняется, аккаунт удаляется — и снимок продолжал бы показывать имя
        того, кто попросил себя забыть. Всё это один запрос на страницу, а не
        запрос на строку.

        Страница режется по границе свёртки, а не по числу строк. Десять
        человек, оценивших одну реплику, — это одно событие, и разорванное
        границей страницы оно показалось бы двумя одинаковыми строками с
        разными счётчиками. Поэтому последняя группа, у которой может быть
        продолжение, целиком уезжает на следующую страницу, а курсор
        указывает на её первую строку.
        """
        rows = await self._page_rows(
            user_id,
            limit=limit,
            cursor=cursor,
            locale=locale,
            unread_only=unread_only,
        )
        has_more = len(rows) > limit
        groups = self._group(rows[: limit + 1] if has_more else rows, locale)

        if has_more and len(groups) > 1:
            # Хвостовая группа может продолжаться за границей выборки: отдаём
            # её следующей странице целиком. Курсор указывает на последнюю
            # показанную строку — предикат строгий, и следующая страница
            # начнётся ровно с первой строки отложенной группы.
            head = groups.pop().group_ids[0]
            boundary = rows[[row[0].id for row in rows].index(head) - 1][0]
        elif has_more:
            # Одна группа длиннее страницы: делить её всё равно придётся,
            # иначе выборка не сдвинется никогда.
            groups = self._group(rows[:limit], locale)
            boundary = rows[limit - 1][0]
        else:
            boundary = None

        return CursorPage(
            items=groups,
            next_cursor=(
                Cursor(created_at=boundary.created_at, item_id=boundary.id).encode()
                if boundary is not None
                else None
            ),
        )

    async def _page_rows(
        self,
        user_id: UUID,
        *,
        limit: int,
        cursor: str | None,
        locale: Locale,
        unread_only: bool,
    ) -> list[FeedRow]:
        """Строки ленты с запасом: на одну больше запрошенного размера страницы.

        Запас и есть ответ на вопрос «есть ли продолжение»: считать его
        отдельным `COUNT(*)` значило бы читать весь набор ради одного бита.
        """
        stmt = (
            select(Notification, User, PostTranslation.title, PostTranslation.slug)
            .outerjoin(User, User.id == Notification.actor_id)
            .outerjoin(Post, Post.id == Notification.post_id)
            .outerjoin(
                PostTranslation,
                (PostTranslation.post_id == Post.id) & (PostTranslation.locale == locale),
            )
            .where(Notification.user_id == user_id)
        )
        if unread_only:
            stmt = stmt.where(Notification.read_at.is_(None))
        if cursor:
            stmt = stmt.where(
                Cursor.decode(cursor).before(Notification.created_at, Notification.id),
            )
        rows = await self._session.execute(
            stmt.order_by(
                Notification.created_at.desc(),
                Notification.id.desc(),
            ).limit(limit + 1),
        )
        return list(rows.all())

    def _group(self, rows: list[FeedRow], locale: Locale) -> list[NotificationRead]:
        """Сворачивает соседние одинаковые события в одну строку."""
        views: list[NotificationRead] = []
        for notification, actor, post_title, post_slug in rows:
            view = self._to_read(notification, actor, post_title, post_slug, locale)
            previous = views[-1] if views else None
            if (
                previous is not None
                and notification.kind in _GROUPED
                and previous.kind == notification.kind
                and _group_key(previous) is not None
                and _group_key(previous) == _group_key(view)
            ):
                previous.group_count += 1
                previous.group_ids.append(notification.id)
                # Непрочитанной группа считается, если непрочитано хоть одно.
                previous.is_unread = previous.is_unread or view.is_unread
                continue
            view.group_ids = [notification.id]
            views.append(view)
        return views

    def _to_read(
        self,
        row: Notification,
        actor: User | None,
        post_title: str | None,
        post_slug: str | None,
        locale: Locale,
    ) -> NotificationRead:
        """Строка ленты."""
        payload: dict[str, object] = row.payload or {}
        return NotificationRead(
            id=row.id,
            kind=row.kind,
            actor=(
                NotificationActor(
                    display_name=actor.display_name,
                    slug=actor.slug,
                    avatar_url=actor.avatar_url,
                )
                if actor is not None
                else None
            ),
            title=_TITLES[locale][row.kind],
            excerpt=_optional(payload.get("excerpt")),
            post_title=post_title,
            post_slug=post_slug,
            comment_id=row.comment_id,
            url=self._link(row.kind, post_slug, row.comment_id, locale),
            created_at=row.created_at,
            is_unread=row.read_at is None,
        )

    @staticmethod
    def _link(
        kind: NotificationKind,
        post_slug: str | None,
        comment_id: UUID | None,
        locale: Locale,
    ) -> str | None:
        """Адрес, куда ведёт строка ленты: материал и якорь на реплику.

        Слаг взят из версии на языке читателя, поэтому и адрес собирается на
        нём: английский слаг под русским маршрутом дал бы 404.
        """
        if not post_slug:
            return None
        page = article_path(locale, post_slug)
        if kind in _WHOLE_PAGE:
            return page
        anchor = f"#comment-{comment_id}" if comment_id else "#comments"
        return f"{page}{anchor}"


def _group_key(view: NotificationRead) -> str | None:
    """Что объединяет свёрнутую группу: реплика у голосов, материал у реакций."""
    if view.kind == NotificationKind.POST_REACTION:
        return view.post_slug
    return str(view.comment_id) if view.comment_id else None


def _optional(value: object) -> str | None:
    """То же, но пустая строка означает «нечего показывать»."""
    return value if isinstance(value, str) and value else None
