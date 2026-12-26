"""Ссылки профиля: разбор, защита и видимость снаружи.

Поле открытое: его пишет читатель, а показывает страница профиля любому, кто
её открыл. Поэтому проверок здесь две породы — «приводим к порядку то, что
принесли» и «не пускаем то, чего быть не должно».
"""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.users.links import LinkError, clean, normalise
from app.features.users.schemas import UserUpdate
from app.features.users.service import UserService
from app.models import User, UserSettings
from app.shared.enums import UserRole
from tests.conftest import as_user

API = "/api/v1"
ME = f"{API}/me"


@pytest.fixture
async def reader(session: AsyncSession) -> User:
    """Обычный читатель с подтверждённой почтой и настройками по умолчанию."""
    user = User(
        email="links@shakhbanov.org",
        display_name="Читатель",
        slug="links-reader",
        role=UserRole.READER,
        email_verified_at=datetime.now(UTC),
    )
    user.settings = UserSettings()
    session.add(user)
    await session.commit()
    return user


@pytest.mark.parametrize(
    ("key", "raw", "expected"),
    [
        ("telegram", "@zurab", "https://t.me/zurab"),
        ("telegram", "zurab", "https://t.me/zurab"),
        ("telegram", "t.me/zurab", "https://t.me/zurab"),
        ("telegram", "https://telegram.me/zurab/", "https://telegram.me/zurab"),
        ("github", "https://github.com/zurab?tab=repositories", "https://github.com/zurab"),
        ("github", "  zurab  ", "https://github.com/zurab"),
        ("linkedin", "zurab", "https://www.linkedin.com/in/zurab"),
        ("linkedin", "https://ru.linkedin.com/in/zurab", "https://ru.linkedin.com/in/zurab"),
        ("x", "@zurab", "https://x.com/zurab"),
        ("x", "https://twitter.com/zurab", "https://twitter.com/zurab"),
        # Регистр и `www.` — то же место, а не другое.
        ("github", "https://WWW.GITHUB.COM/zurab", "https://github.com/zurab"),
    ],
)
def test_link_is_brought_to_one_shape(key: str, raw: str, expected: str) -> None:
    """Читатель приносит ссылку как придётся, хранится она в одном виде."""
    assert normalise(key, raw) == expected


@pytest.mark.parametrize(
    ("key", "raw"),
    [
        # Схема: `javascript:` в поле, которое станет href на чужой странице.
        ("telegram", "javascript:alert(1)"),
        ("github", "data:text/html,<script>alert(1)</script>"),
        # Чужой хост под видом своего — классическая подмена через логин.
        ("telegram", "https://evil.example.org/t.me/zurab"),
        ("telegram", "https://t.me.evil.example.org/zurab"),
        ("github", "https://github.com.evil.example.org/zurab"),
        # Своя площадка, но без имени пользователя: ссылка в никуда.
        ("x", "https://x.com/"),
        # Пробел и слэш в имени: это уже не имя.
        ("github", "zu rab"),
        ("telegram", "@zu/rab/../../etc"),
        # Незнакомая площадка.
        ("myspace", "zurab"),
    ],
)
def test_bad_link_is_refused(key: str, raw: str) -> None:
    """Всё, что не ведёт на объявленную площадку, отвергается."""
    with pytest.raises(LinkError):
        normalise(key, raw)


def test_empty_value_removes_the_link() -> None:
    """Очищенное поле стирает сохранённое, а не сохраняет пустоту.

    Форма профиля присылает все поля разом: без этого правила снять ссылку
    было бы нечем.
    """
    assert clean({"github": "zurab", "telegram": "   "}) == {"github": "https://github.com/zurab"}


def test_links_keep_the_order_of_networks() -> None:
    """Порядок задают площадки, а не то, как их прислал клиент."""
    links = clean({"x": "zurab", "github": "zurab", "telegram": "zurab"})

    assert list(links) == ["telegram", "github", "x"]


def test_schema_turns_a_bad_link_into_a_field_error() -> None:
    """Отказ разбора — ошибка валидации, а не пятисотка на сохранении."""
    with pytest.raises(ValidationError):
        UserUpdate(links={"telegram": "javascript:alert(1)"})


async def test_profile_saves_and_returns_links(client: AsyncClient, reader: User) -> None:
    """Сохранённое возвращается уже приведённым к общему виду."""
    response = await client.patch(
        ME,
        json={"links": {"github": "@zurab", "x": "https://twitter.com/zurab"}},
        headers=as_user(reader),
    )

    assert response.status_code == 200
    assert response.json()["links"] == {
        "github": "https://github.com/zurab",
        "x": "https://twitter.com/zurab",
    }


async def test_bad_link_answers_with_a_readable_message(
    client: AsyncClient,
    reader: User,
) -> None:
    """Отказ доезжает до формы словами, а не списком объектов Pydantic."""
    response = await client.patch(
        ME,
        json={"links": {"telegram": "https://evil.example.org/zurab"}},
        headers=as_user(reader),
    )

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "Telegram: это адрес не Telegram"


async def test_public_page_shows_links(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Ссылки видны на странице читателя — за ними туда и приходят."""
    await UserService(session).update_profile(reader, UserUpdate(links={"github": "zurab"}))

    response = await client.get(f"{API}/authors/{reader.slug}")

    assert response.status_code == 200
    assert response.json()["links"] == {"github": "https://github.com/zurab"}


async def test_private_profile_hides_links(
    client: AsyncClient,
    session: AsyncSession,
    reader: User,
) -> None:
    """Тумблер приватности гасит ссылки вместе с «о себе».

    И то и другое — рассказ о себе посторонним: гасить половину значило бы
    обещать закрытый профиль и оставить в нём имя в четырёх соцсетях.
    """
    service = UserService(session)
    await service.update_profile(reader, UserUpdate(bio="Обо мне", links={"github": "zurab"}))
    reader.settings = reader.settings or UserSettings(user_id=reader.id)
    reader.settings.profile_public = False
    await session.commit()

    body = (await client.get(f"{API}/authors/{reader.slug}")).json()

    assert body["links"] == {}
    assert body["bio"] is None
