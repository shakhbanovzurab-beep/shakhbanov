"""Публикация материала: содержимое и дата содержательной правки."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.editing import PostEditor
from app.features.posts.schemas import PostUpdate, TranslationWrite
from app.models import User
from app.shared.enums import Locale, PostStatus
from tests.post_publishing.publishing_forms import BODY, _payload, _translation


async def test_content_features_are_derived_from_the_text(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Объём, время чтения и HTML — функции Markdown, а не поля формы."""
    post = await PostEditor(session).create(_payload("Разбор ряда"), editor)

    assert post.word_count > 0
    assert post.reading_time_minutes >= 1
    assert "<h1" in post.body_html
    assert [item.title for item in post.toc] == ["Ещё"]


async def test_publishing_stamps_the_date(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    post = await PostEditor(session).create(
        _payload("Свежий", status=PostStatus.PUBLISHED),
        editor,
    )

    assert post.published_at is not None


async def test_draft_has_no_publication_date(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    post = await PostEditor(session).create(_payload("Черновик"), editor)

    assert post.published_at is None


async def test_translation_is_replaced_in_place(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Правка языковой версии не плодит вторую строку того же языка."""
    posts = PostEditor(session)
    created = await posts.create(_payload("Было"), editor)

    updated = await posts.update(
        created.id,
        PostUpdate(translations=[_translation("Стало")]),
        editor,
    )

    assert updated.title == "Стало"
    assert updated.available_locales == [Locale.RU]


async def test_content_date_is_set_on_creation(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Новый материал написан целиком, поэтому дата содержания у него есть сразу."""
    detail = await PostEditor(session).create(_payload("Градиентный спуск"), editor)

    assert detail.content_updated_at is not None


async def test_content_date_moves_only_on_a_real_edit(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Правка текста двигает дату изменения, правка тегов — нет.

    `updated_at` двигала любая запись в строку, включая денормализацию
    счётчиков и переиндексацию, и как сигнал свежести была бесполезна: все
    материалы объявляли одинаковый момент изменения. Здесь проверяется, что
    новая дата реагирует именно на содержание.
    """
    posts = PostEditor(session)
    created = await posts.create(_payload("Марковские цепи"), editor)
    after_create = created.content_updated_at
    assert after_create is not None

    # Правка, не касающаяся текста: обложка.
    untouched = await posts.update(
        created.id,
        PostUpdate(cover_url="https://cdn.example/x.png"),
        editor,
    )
    assert untouched.content_updated_at == after_create

    # Повторная отправка того же текста — тоже не правка.
    same = await posts.update(
        created.id,
        PostUpdate(translations=[_translation("Марковские цепи")]),
        editor,
    )
    assert same.content_updated_at == after_create

    # А вот изменение тела — правка.
    edited = await posts.update(
        created.id,
        PostUpdate(
            translations=[
                TranslationWrite(
                    locale=Locale.RU,
                    title="Марковские цепи",
                    lead="Лид «Марковские цепи».",
                    body_md=BODY + "\n## Дополнение\n\nНовый раздел.\n",
                ),
            ],
        ),
        editor,
    )
    assert edited.content_updated_at is not None
    assert edited.content_updated_at > after_create
