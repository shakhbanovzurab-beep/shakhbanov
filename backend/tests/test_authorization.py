"""Матрица прав: кто и что вправе сделать.

Каждая критическая находка аудита по правам жила в пути, где не было ни одной
проверки на «а что, если это сделает не тот». Здесь эта проверка есть для
каждого изменяющего маршрута и для каждой роли.
"""

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import PermissionDeniedError
from app.features.leo.models import Conversation
from app.features.posts.editing import PostEditor
from app.features.posts.schemas import PostCreate, PostUpdate, TranslationWrite
from app.models import User
from app.shared.enums import Locale, PostStatus, UserRole
from tests.conftest import as_guest, as_user, make_post

API = "/api/v1"


def _payload(title: str, *, status: PostStatus = PostStatus.DRAFT) -> PostCreate:
    """Минимальный материал для проверки прав."""
    return PostCreate(
        status=status,
        translations=[
            TranslationWrite(
                locale=Locale.RU,
                title=title,
                lead="Лид материала.",
                body_md="# Заголовок\n\nТекст.",
            ),
        ],
    )


@pytest.fixture
async def reader(session: AsyncSession) -> User:
    """Обычный читатель без редакционных прав."""
    user = User(
        email="reader@example.com",
        display_name="Читатель",
        slug="reader-authz",
        role=UserRole.READER,
    )
    session.add(user)
    await session.commit()
    return user


@pytest.fixture
async def other_author(session: AsyncSession) -> User:
    """Второй автор: чужой для материалов первого."""
    user = User(
        email="second@example.com",
        display_name="Второй автор",
        slug="second-author",
        role=UserRole.AUTHOR,
    )
    session.add(user)
    await session.commit()
    return user


# --- Правка материала: P1-02 ---


async def test_author_cannot_edit_someone_elses_post(
    session: AsyncSession,
    author: User,
    other_author: User,
) -> None:
    """Автор правит только своё.

    Маршрут требовал редакцию и тут же выбрасывал пользователя в `_`, а
    редактор материала о нём не знал вовсе: любой автор мог переписать, снять
    с публикации, переименовать или переадресовать чужую статью — включая
    статью главного редактора, — и в базе не оставалось следа, кто это сделал.
    """
    post = await make_post(session, author, slug="mine", title_ru="Моё")
    posts = PostEditor(session)

    with pytest.raises(PermissionDeniedError) as exc:
        await posts.update(post.id, PostUpdate(slug="hijacked"), other_author)

    assert exc.value.code == "not_post_owner"


async def test_author_edits_own_post(session: AsyncSession, author: User) -> None:
    """Своё автор правит свободно."""
    post = await make_post(session, author, slug="own", title_ru="Своё", status=PostStatus.DRAFT)

    updated = await PostEditor(session).update(post.id, PostUpdate(slug="own-fixed"), author)

    assert updated.slug == "own-fixed"


async def test_editor_edits_any_post(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Редактор отвечает за выпуск, поэтому правит любой материал."""
    post = await make_post(session, author, slug="theirs", title_ru="Чужое")

    updated = await PostEditor(session).update(post.id, PostUpdate(is_indexable=False), editor)

    assert updated.is_indexable is False


async def test_edit_records_who_did_it(session: AsyncSession, author: User, editor: User) -> None:
    """След правки остаётся: у модерации комментариев он был, у материалов — нет."""
    post = await make_post(session, author, slug="tracked", title_ru="Отслеженное")

    await PostEditor(session).update(post.id, PostUpdate(is_indexable=False), editor)

    await session.refresh(post)
    assert post.edited_by_id == editor.id


async def test_author_cannot_publish(session: AsyncSession, author: User) -> None:
    """Автор доводит черновик, выпускает редактор."""
    with pytest.raises(PermissionDeniedError) as exc:
        await PostEditor(session).create(
            _payload("Сразу в эфир", status=PostStatus.PUBLISHED),
            author,
        )

    assert exc.value.code == "not_editor"


async def test_author_cannot_unpublish_own_post(session: AsyncSession, author: User) -> None:
    """Снять с публикации своё автор тоже не может: это выпуск наоборот."""
    post = await make_post(session, author, slug="live", title_ru="В эфире")

    with pytest.raises(PermissionDeniedError):
        await PostEditor(session).update(post.id, PostUpdate(status=PostStatus.ARCHIVED), author)


async def test_editor_publishes(session: AsyncSession, editor: User) -> None:
    """Редактор выпускает материал."""
    post = await PostEditor(session).create(
        _payload("Выпуск", status=PostStatus.PUBLISHED),
        editor,
    )

    assert post.published_at is not None


# --- Диалоги агента: P1-01 ---


async def test_threads_are_empty_without_identity(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Запрос без опознанного обратившегося не видит ничего.

    Проверено на живом стенде до правки: `GET /api/v1/leo/threads` без единой
    cookie отдавал четырнадцать диалогов, три из которых принадлежали вошедшим
    аккаунтам, включая администратора.
    """
    session.add_all(
        [
            Conversation(user_id=author.id, locale=Locale.RU, title="Аккаунт"),
            Conversation(anonymous_id="stranger", locale=Locale.RU, title="Гость"),
        ],
    )
    await session.commit()

    response = await client.get(f"{API}/leo/threads")

    assert response.status_code == 200
    assert response.json() == []


async def test_guest_sees_only_own_threads(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Гость видит свои диалоги и только их."""
    session.add_all(
        [
            Conversation(anonymous_id="me", locale=Locale.RU, title="Моё"),
            Conversation(anonymous_id="not-me", locale=Locale.RU, title="Чужое"),
            Conversation(user_id=author.id, locale=Locale.RU, title="Аккаунт"),
        ],
    )
    await session.commit()

    response = await client.get(f"{API}/leo/threads", headers=as_guest("me"))

    assert [row["title"] for row in response.json()] == ["Моё"]


async def test_thread_read_is_owner_only(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Чтение диалога целиком — только своего."""
    owned = Conversation(user_id=author.id, locale=Locale.RU, title="Личное")
    session.add(owned)
    await session.commit()

    stranger = await client.get(f"{API}/leo/threads/{owned.id}", headers=as_guest("me"))
    owner = await client.get(f"{API}/leo/threads/{owned.id}", headers=as_user(author))

    assert stranger.status_code == 403
    assert owner.status_code == 200


async def test_thread_read_returns_messages(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Реплика читателя не имеет блоков — и это не повод для пятисотки.

    Схема требовала список, а в базе у пользовательских реплик лежит NULL:
    `GET /leo/threads/{id}` отвечал пятисоткой на любой существующий диалог,
    включая собственный диалог владельца.
    """
    from app.features.leo.models import Message  # noqa: PLC0415 — только для теста

    conversation = Conversation(user_id=author.id, locale=Locale.RU, title="С репликами")
    session.add(conversation)
    await session.commit()
    session.add(Message(conversation_id=conversation.id, role="user", content="Вопрос"))
    await session.commit()

    response = await client.get(f"{API}/leo/threads/{conversation.id}", headers=as_user(author))

    assert response.status_code == 200
    assert response.json()["messages"][0]["blocks"] == []


async def test_feedback_on_a_foreign_message_is_refused(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Оценить можно только реплику из своего диалога."""
    from app.features.leo.models import Message  # noqa: PLC0415 — только для теста

    conversation = Conversation(user_id=author.id, locale=Locale.RU)
    session.add(conversation)
    await session.commit()
    message = Message(conversation_id=conversation.id, role="assistant", content="Ответ")
    session.add(message)
    await session.commit()

    response = await client.post(
        f"{API}/leo/feedback",
        json={"message_id": str(message.id), "rating": -1},
        headers=as_guest("stranger"),
    )

    assert response.status_code == 404
    await session.refresh(conversation)
    assert not conversation.is_flagged


# --- Разделение ролей: P2-18 ---


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        ("/moderation/comments", {"editor", "admin"}),
        ("/admin/dashboard", {"author", "editor", "admin"}),
        ("/admin/recsys/quality", {"editor", "admin"}),
        ("/admin/leo/usage", {"admin"}),
    ],
)
async def test_role_matrix_for_editorial_endpoints(
    client: AsyncClient,
    author: User,
    editor: User,
    admin: User,
    reader: User,
    path: str,
    allowed: set[str],
) -> None:
    """Каждая роль видит ровно то, что ей положено.

    Прежде «автор» и «администратор» отличались двумя эндпоинтами настроек:
    автор видел очередь модерации всего сайта, качество выдачи и расход на
    модель в долларах.
    """
    actors: dict[str, User] = {
        "reader": reader,
        "author": author,
        "editor": editor,
        "admin": admin,
    }
    for role, user in actors.items():
        response = await client.get(f"{API}{path}", headers=as_user(user))
        expected_ok = role in allowed
        assert (response.status_code == 200) is expected_ok, (
            f"{role} → {path}: получил {response.status_code}"
        )


async def test_anonymous_is_refused_everywhere(client: AsyncClient) -> None:
    """Без аккаунта редакционные разделы не открываются вовсе."""
    for path in ("/moderation/comments", "/admin/dashboard", "/admin/leo/usage"):
        assert (await client.get(f"{API}{path}")).status_code == 401


# --- Отзыв сессий: P2-26 ---


async def test_access_token_dies_with_session_version(
    client: AsyncClient,
    session: AsyncSession,
    author: User,
) -> None:
    """Выход со всех устройств обесценивает уже выданный access-токен.

    Раньше гасились только refresh-токены, а прежний access жил ещё четверть
    часа: «выход со всех устройств» на пятнадцать минут оставлял чужую вкладку
    внутри аккаунта.
    """
    headers = as_user(author)
    assert (await client.get(f"{API}/me", headers=headers)).status_code == 200

    author.token_version += 1
    await session.commit()

    assert (await client.get(f"{API}/me", headers=headers)).status_code == 401


# --- Загрузки и вложения ---


async def test_upload_requires_an_account(client: AsyncClient) -> None:
    """Аноним не грузит файлы на публичный CDN."""
    files: dict[str, Any] = {"file": ("a.txt", b"hello", "text/plain")}
    assert (await client.post(f"{API}/media/upload", files=files)).status_code == 401


async def test_foreign_attachment_cannot_be_borrowed(
    session: AsyncSession,
    author: User,
    other_author: User,
) -> None:
    """Свободное вложение — тоже чужое, если его загрузил не ты."""
    from app.features.comments.models import CommentAttachment  # noqa: PLC0415 — только для теста
    from app.features.comments.service import CommentService  # noqa: PLC0415 — только для теста

    attachment = CommentAttachment(
        file_name="a.png",
        file_size=10,
        content_type="image/png",
        storage_key="uploads/a.png",
        uploaded_by_id=other_author.id,
    )
    session.add(attachment)
    await session.commit()

    service = CommentService(session)
    loaded = await service._load_attachments([attachment.id], author)

    assert loaded == []


async def test_unknown_attachment_id_is_ignored(session: AsyncSession, author: User) -> None:
    """Несуществующий идентификатор не ломает отправку комментария."""
    from app.features.comments.service import CommentService  # noqa: PLC0415 — только для теста

    assert await CommentService(session)._load_attachments([uuid4()], author) == []
