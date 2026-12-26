"""Заметки, созданные выделением фрагмента статьи."""

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import affected_rows
from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.pagination import Cursor, CursorPage
from app.features.notes.models import Note
from app.features.notes.schemas import NoteCreate, NoteRead, NoteUpdate
from app.features.posts.models import Post, PostTranslation
from app.shared.enums import Locale, PostStatus

DEFAULT_PAGE: Final = 24
MAX_PAGE: Final = 60

# Сколько знаков поискового запроса имеет смысл: длиннее — это уже не поиск по
# своим заметкам, а способ прислать в LIKE выражение на килобайт.
MAX_QUERY_CHARS: Final = 120


class NoteService:
    """Создание, список, правка и удаление заметок читателя."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, user_id: UUID, payload: NoteCreate) -> tuple[Note, bool]:
        """Сохраняет выделенный фрагмент вместе с якорем на позицию.

        Повторное сохранение того же фрагмента из того же материала не создаёт
        второй строки, а возвращает первую. Выделение сохраняют двойным
        нажатием чаще, чем кажется, и лента дублей в кабинете — это то, что
        читатель потом разгребает руками.
        """
        post = await self._post(payload)
        if post is None or not post.is_public:
            raise NotFoundError("Материал не найден")

        existing = await self._session.scalar(
            select(Note).where(
                Note.user_id == user_id,
                Note.post_id == post.id,
                Note.text == payload.text,
            ),
        )
        if existing is not None:
            return existing, True

        note = Note(
            user_id=user_id,
            post_id=post.id,
            text=payload.text,
            anchor_start=payload.anchor_start,
            anchor_end=payload.anchor_end,
            comment=payload.comment,
        )
        self._session.add(note)
        await self._session.commit()
        return note, False

    async def _post(self, payload: NoteCreate) -> Post | None:
        """Материал, к которому привязана заметка: по идентификатору или слагу."""
        if payload.post_id is not None:
            return await self._session.get(Post, payload.post_id)
        rows = await self._session.execute(select(Post).where(Post.slug == payload.post_slug))
        return rows.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: UUID,
        locale: Locale,
        *,
        limit: int = DEFAULT_PAGE,
        cursor: str | None = None,
        query: str | None = None,
        post_id: UUID | None = None,
        note_id: UUID | None = None,
    ) -> CursorPage[NoteRead]:
        """Заметки читателя с названием материала-источника.

        Материал подтягивается внешним соединением, а не внутренним. Раньше
        соединение было внутренним и шло по одному языку: заметка к материалу,
        у которого нет перевода на язык читателя, исчезала из кабинета
        целиком — не «без названия», а совсем.
        """
        stmt = (
            select(Note, PostTranslation.title, Post.slug, Post.status)
            .outerjoin(Post, Post.id == Note.post_id)
            .outerjoin(
                PostTranslation,
                (PostTranslation.post_id == Post.id) & (PostTranslation.locale == locale),
            )
            .where(Note.user_id == user_id)
        )
        if post_id is not None:
            stmt = stmt.where(Note.post_id == post_id)
        if note_id is not None:
            stmt = stmt.where(Note.id == note_id)
        if query:
            # Поиск идёт по своим заметкам: их у читателя десятки, и предикат
            # по владельцу уже отсекает всё остальное индексом. Полнотекстовый
            # индекс на такой выборке не окупается.
            needle = f"%{query.strip()[:MAX_QUERY_CHARS]}%"
            stmt = stmt.where(Note.text.ilike(needle) | Note.comment.ilike(needle))
        if cursor:
            position = Cursor.decode(cursor)
            stmt = stmt.where(
                position.before(Note.created_at, Note.id),
            )

        rows = list(
            (
                await self._session.execute(
                    stmt.order_by(Note.created_at.desc(), Note.id.desc()).limit(limit + 1),
                )
            ).all(),
        )
        has_more = len(rows) > limit
        rows = rows[:limit]

        items = [
            NoteRead(
                id=note.id,
                text=note.text,
                comment=note.comment,
                post_id=note.post_id,
                post_slug=slug,
                post_title=title,
                post_available=status == PostStatus.PUBLISHED,
                url=self._link(slug, status, note.anchor_start),
                anchor_start=note.anchor_start,
                anchor_end=note.anchor_end,
                created_at=note.created_at,
                updated_at=note.updated_at,
            )
            for note, title, slug, status in rows
        ]
        last = rows[-1][0] if rows else None
        next_cursor = (
            Cursor(created_at=last.created_at, item_id=last.id).encode()
            if has_more and last is not None
            else None
        )
        return CursorPage(items=items, next_cursor=next_cursor)

    @staticmethod
    def _link(slug: str | None, status: PostStatus | None, anchor: int | None) -> str | None:
        """Адрес исходного фрагмента.

        Якорь передаётся позицией в тексте: страница статьи умеет по ней
        подсветить фрагмент. Материал мог быть переписан после сохранения, и
        позиция перестанет совпадать — поэтому подсветка на стороне страницы
        сверяется с самим текстом заметки, а не слепо доверяет числу.
        """
        if not slug or status != PostStatus.PUBLISHED:
            return None
        return f"/blog/{slug}" + (f"#note-{anchor}" if anchor is not None else "")

    async def one_for_user(self, user_id: UUID, note_id: UUID, locale: Locale) -> NoteRead:
        """Одна своя заметка в том же виде, в каком её показывает список."""
        page = await self.list_for_user(user_id, locale, limit=1, note_id=note_id)
        if not page.items:
            raise NotFoundError("Заметка не найдена")
        return page.items[0]

    async def count_for_user(self, user_id: UUID) -> int:
        """Сколько всего заметок у читателя."""
        return (
            await self._session.scalar(
                select(func.count()).select_from(Note).where(Note.user_id == user_id),
            )
        ) or 0

    async def update(self, user_id: UUID, note_id: UUID, payload: NoteUpdate) -> Note:
        """Правит свою приписку к заметке; чужую заметку править нельзя."""
        note = await self._own(user_id, note_id)
        note.comment = payload.comment
        note.updated_at = datetime.now(UTC)
        await self._session.commit()
        await self._session.refresh(note)
        return note

    async def delete(self, user_id: UUID, note_id: UUID) -> None:
        """Удаляет заметку; чужую удалить нельзя."""
        note = await self._own(user_id, note_id)
        await self._session.delete(note)
        await self._session.commit()

    async def delete_many(self, user_id: UUID, ids: list[UUID]) -> int:
        """Удаляет несколько своих заметок разом.

        Предикат по владельцу стоит в самом запросе: без него достаточно
        подставить чужой идентификатор в список, чтобы удалить чужое. Чужие
        идентификаторы просто ни во что не попадают, и по числу удалённых о
        них ничего не узнать — оно считается только по своим.
        """
        if not ids:
            return 0
        result = await self._session.execute(
            delete(Note).where(Note.user_id == user_id, Note.id.in_(ids)),
        )
        await self._session.commit()
        return affected_rows(result)

    async def _own(self, user_id: UUID, note_id: UUID) -> Note:
        """Своя заметка по идентификатору."""
        note = await self._session.get(Note, note_id)
        if note is None:
            raise NotFoundError("Заметка не найдена")
        if note.user_id != user_id:
            raise PermissionDeniedError("Это чужая заметка")
        return note
