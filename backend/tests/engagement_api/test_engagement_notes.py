"""Вовлечённость: заметки."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PermissionDeniedError
from app.features.notes.schemas import NoteCreate
from app.features.notes.service import NoteService
from app.models import User
from app.models import User as UserModel
from app.shared.enums import Locale
from tests.conftest import make_post


async def test_note_is_saved_with_source(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="noted", title_ru="С заметкой")
    service = NoteService(session)

    await service.create(author.id, NoteCreate(post_id=post.id, text="Важный фрагмент"))
    page = await service.list_for_user(author.id, Locale.RU, limit=10)

    assert await service.count_for_user(author.id) == 1
    assert page.items[0].text == "Важный фрагмент"
    assert page.items[0].post_title == "С заметкой"
    assert page.items[0].post_slug == "noted"
    assert page.items[0].post_available is True


async def test_note_names_the_post_by_slug(session: AsyncSession, author: User) -> None:
    """Материал можно назвать слагом.

    Панель Leo видит адрес страницы, а не идентификатор материала: гонять её за
    ним отдельным запросом ради одной заметки незачем.
    """
    await make_post(session, author, slug="by-slug", title_ru="По слагу")
    service = NoteService(session)

    await service.create(author.id, NoteCreate(post_slug="by-slug", text="Через слаг"))
    page = await service.list_for_user(author.id, Locale.RU, limit=10)

    assert page.items[0].post_slug == "by-slug"


async def test_a_note_without_a_post_is_refused() -> None:
    """Материал должен быть назван — и назван один раз."""
    with pytest.raises(ValidationError):
        NoteCreate(text="Ничей фрагмент")
    with pytest.raises(ValidationError):
        NoteCreate(post_id=uuid4(), post_slug="both", text="Оба сразу")


async def test_note_at_the_limit_is_saved_whole(session: AsyncSession, author: User) -> None:
    post = await make_post(session, author, slug="long-note", title_ru="Длинная заметка")

    note, duplicate = await NoteService(session).create(
        author.id,
        NoteCreate(post_id=post.id, text="а" * 2000),
    )

    assert len(note.text) == 2000
    assert duplicate is False


async def test_note_longer_than_the_limit_is_refused() -> None:
    """Обрезать молча нельзя.

    Прежде текст резался на две тысячи знаков прямо в сервисе: читатель
    сохранял выделение и находил в кабинете его половину, не узнав об этом
    ничего. Отказ честнее половины.
    """
    with pytest.raises(ValidationError):
        NoteCreate(post_slug="any", text="а" * 2001)


async def test_the_same_fragment_is_not_saved_twice(
    session: AsyncSession,
    author: User,
) -> None:
    """Двойное нажатие не заводит вторую заметку."""
    post = await make_post(session, author, slug="twice", title_ru="Дважды")
    service = NoteService(session)

    first, was_duplicate = await service.create(
        author.id,
        NoteCreate(post_id=post.id, text="Один и тот же фрагмент"),
    )
    second, is_duplicate = await service.create(
        author.id,
        NoteCreate(post_id=post.id, text="Один и тот же фрагмент"),
    )

    assert was_duplicate is False
    assert is_duplicate is True
    assert first.id == second.id
    assert await service.count_for_user(author.id) == 1


async def test_deleting_someone_elses_note_is_forbidden(
    session: AsyncSession,
    author: User,
) -> None:
    post = await make_post(session, author, slug="mine", title_ru="Моя")
    stranger = UserModel(email="stranger@example.com", display_name="Чужой", slug="chuzhoi")
    session.add(stranger)
    await session.commit()
    note, _ = await NoteService(session).create(
        author.id,
        NoteCreate(post_id=post.id, text="Текст"),
    )

    with pytest.raises(PermissionDeniedError):
        await NoteService(session).delete(stranger.id, note.id)


async def test_bulk_delete_never_touches_someone_elses_note(
    session: AsyncSession,
    author: User,
) -> None:
    """Чужой идентификатор в списке не удаляет чужую заметку.

    Массовое удаление принимает список идентификаторов от клиента, и предикат
    по владельцу — единственное, что отделяет «убрать своё» от «убрать любое».
    """
    post = await make_post(session, author, slug="bulk", title_ru="Пачкой")
    stranger = UserModel(email="bulk@example.com", display_name="Чужой", slug="bulk-stranger")
    session.add(stranger)
    await session.commit()
    service = NoteService(session)
    mine, _ = await service.create(author.id, NoteCreate(post_id=post.id, text="Моя заметка"))
    theirs, _ = await service.create(stranger.id, NoteCreate(post_id=post.id, text="Чужая"))

    removed = await service.delete_many(author.id, [mine.id, theirs.id])

    assert removed == 1
    assert await service.count_for_user(stranger.id) == 1
