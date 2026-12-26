"""Запросы к БД для слайса материалов."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, case, or_, select

from app.core.pagination import capped_count
from app.features.posts.models import Post, PostSlugHistory, PostTranslation, ReadingProgress
from app.features.posts.schemas import PostListFilters
from app.features.posts.selections import PostSelections
from app.shared.enums import Locale, PostStatus

_NEW_POST_WINDOW = timedelta(days=14)
_PROGRESS_STARTED = 0.05
_PROGRESS_ALMOST_DONE = 0.95


class PostRepository(PostSelections):
    """Инкапсулирует SQL слайса: сервис не собирает запросы руками."""

    async def list_published(
        self,
        filters: PostListFilters,
        locale: Locale,
        *,
        limit: int,
        offset: int,
    ) -> tuple[Sequence[Post], int]:
        """Страница опубликованных материалов и общее число подходящих.

        «Сейчас» вычисляется один раз на оба запроса: раньше страница и её
        счётчик брали время независимо, и материал, опубликованный между
        двумя вызовами, попадал в `total`, но не в `items`.
        """
        now = datetime.now(UTC)
        stmt = self._apply_filters(self._published(now=now), filters, locale)
        # Счётчик считает по тем же строкам, но не дальше потолка: точное число
        # материалов в каталоге не нужно ни одному потребителю страницы, а его
        # вычисление читало весь отфильтрованный набор на каждый запрос.
        total_stmt = capped_count(
            self._apply_filters(
                select(Post.id).where(
                    Post.status == PostStatus.PUBLISHED,
                    Post.published_at <= now,
                ),
                filters,
                locale,
            )
        )
        stmt = self._apply_sort(stmt, filters.sort).limit(limit).offset(offset)

        rows = (await self._session.scalars(stmt)).unique().all()
        total: int = (await self._session.scalar(total_stmt)) or 0
        return rows, total

    async def get_by_slug(
        self,
        slug: str,
        *,
        locale: Locale | None = None,
        published_only: bool = True,
    ) -> Post | None:
        """Материал по адресу вместе с переводами, телом и тегами.

        Адрес принадлежит языковой версии, поэтому поиск идёт по трём
        namespace сразу и в этом порядке: слаг перевода на языке читателя,
        опознаватель материала (`posts.slug`) и слаг перевода на любом другом
        языке. Порядок и есть разрешение неоднозначности — иначе английский
        адрес одного материала мог бы затенить русский адрес другого.

        Читатель, пришедший не по тому адресу, получает материал, а не 404:
        какой адрес для него канонический, решает страница, сравнивая
        пришедший слаг с адресом своей языковой версии.
        """
        any_locale = select(PostTranslation.post_id).where(PostTranslation.slug == slug)
        conditions: list[ColumnElement[bool]] = [Post.slug == slug, Post.id.in_(any_locale)]
        # `case` вместо нескольких выражений в ORDER BY: приоритет обязан быть
        # одним числом, иначе при совпадении сразу двух namespace порядок
        # строк остаётся на усмотрение планировщика.
        ranks: list[tuple[ColumnElement[bool], int]] = []
        if locale is not None:
            by_locale = select(PostTranslation.post_id).where(
                PostTranslation.locale == locale,
                PostTranslation.slug == slug,
            )
            conditions.append(Post.id.in_(by_locale))
            ranks.append((Post.id.in_(by_locale), 0))
        ranks.append((Post.slug == slug, 1))
        priority = case(*ranks, else_=2)

        stmt = (
            select(Post)
            .where(or_(*conditions))
            .options(*self._with_body())
            .order_by(priority)
            .limit(1)
        )
        if published_only:
            stmt = stmt.where(
                Post.status == PostStatus.PUBLISHED,
                Post.published_at <= datetime.now(UTC),
            )
        return (await self._session.scalars(stmt)).unique().one_or_none()

    async def resolve_historical_slug(self, slug: str, locale: Locale | None = None) -> str | None:
        """Текущий адрес материала, который когда-то жил по этому слагу.

        Возвращается конечный адрес на языке читателя, а не следующее звено
        истории: редирект всегда ведёт на живую страницу за один прыжок.
        """
        address: ColumnElement[str] = Post.slug.label("address")
        if locale is not None:
            translation_slug = (
                select(PostTranslation.slug)
                .where(PostTranslation.post_id == Post.id, PostTranslation.locale == locale)
                .correlate(Post)
                .scalar_subquery()
            )
            # Версии на языке читателя может не быть — тогда адреса на этом
            # языке нет вовсе: `NULL`, и страница отвечает 404. Прежний откат на
            # опознаватель материала уводил `/en/...` редиректом на русский текст.
            address = translation_slug
        stmt = (
            select(address)
            .select_from(Post)
            .join(PostSlugHistory, PostSlugHistory.post_id == Post.id)
            .where(
                PostSlugHistory.slug == slug,
                Post.status == PostStatus.PUBLISHED,
                Post.published_at <= datetime.now(UTC),
            )
        )
        current: str | None = await self._session.scalar(stmt)
        return current

    async def slug_taken(self, slug: str, *, exclude_id: UUID | None = None) -> bool:
        """Занят ли адрес — материалом, его языковой версией или историей.

        Проверяются все три namespace: адрес, выданный новой статье, обязан
        быть свободен и как опознаватель, и как адрес чужой языковой версии,
        и как строка истории. Иначе ссылка начнёт вести не туда, куда
        обещала, — а с историей ещё и молча, через редирект.
        """
        posts = select(Post.id).where(Post.slug == slug)
        translations = select(PostTranslation.post_id).where(PostTranslation.slug == slug)
        history = select(PostSlugHistory.post_id).where(PostSlugHistory.slug == slug)
        if exclude_id is not None:
            posts = posts.where(Post.id != exclude_id)
            translations = translations.where(PostTranslation.post_id != exclude_id)
            history = history.where(PostSlugHistory.post_id != exclude_id)
        taken = select(or_(posts.exists(), translations.exists(), history.exists()))
        return bool(await self._session.scalar(taken))

    async def get_by_id(self, post_id: UUID) -> Post | None:
        """Материал по идентификатору без фильтра публикации."""
        stmt = select(Post).where(Post.id == post_id).options(*self._with_body())
        return (await self._session.scalars(stmt)).unique().one_or_none()

    async def list_by_ids(
        self,
        post_ids: Sequence[UUID],
        locale: Locale | None = None,
    ) -> list[Post]:
        """Материалы по списку идентификаторов с сохранением порядка запроса.

        С языком — только материалы, у которых есть версия на нём: так
        приходят кандидаты рекомендателя, избранное и «продолжить чтение».
        """
        if not post_ids:
            return []
        stmt = self._published(locale=locale).where(Post.id.in_(post_ids))
        rows = (await self._session.scalars(stmt)).unique().all()
        order = {pid: i for i, pid in enumerate(post_ids)}
        return sorted(rows, key=lambda p: order.get(p.id, len(order)))

    async def get_progress(self, user_id: UUID, post_id: UUID) -> ReadingProgress | None:
        """Прогресс чтения конкретного материала."""
        return await self._session.get(ReadingProgress, (user_id, post_id))

    async def list_unfinished(self, user_id: UUID, limit: int) -> Sequence[ReadingProgress]:
        """Начатые, но не дочитанные материалы для блока «Продолжить чтение»."""
        stmt = (
            select(ReadingProgress)
            .where(
                ReadingProgress.user_id == user_id,
                ReadingProgress.completed_at.is_(None),
                ReadingProgress.percent > _PROGRESS_STARTED,
                ReadingProgress.percent < _PROGRESS_ALMOST_DONE,
            )
            .order_by(ReadingProgress.updated_at.desc())
            .limit(limit)
        )
        return (await self._session.scalars(stmt)).all()

    @staticmethod
    def is_new(post: Post) -> bool:
        """Метка «новое» на карточке — материал моложе двух недель."""
        if post.published_at is None:
            return False
        return datetime.now(UTC) - post.published_at < _NEW_POST_WINDOW
