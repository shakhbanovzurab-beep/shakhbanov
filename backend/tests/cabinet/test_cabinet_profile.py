"""Кабинет: профиль и настройки."""

from datetime import timedelta

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ConflictError
from app.features.users.schemas import UserSettingsUpdate, UserUpdate
from app.features.users.service import UserService
from app.models import User
from tests.cabinet.conftest import API, ME
from tests.conftest import as_user

# Символ нулевой ширины: невидим, но занимает место в лимите длины.
ZERO_WIDTH = "\u200b"


def test_name_is_measured_in_visible_characters() -> None:
    """Лимит меряется после нормализации, а не по длине присланной строки.

    До неё те же шестьдесят знаков набираются невидимыми символами нулевой
    ширины, и в профиле остаётся имя на две буквы.
    """
    with pytest.raises(ValidationError):
        UserUpdate(display_name="я")
    with pytest.raises(ValidationError):
        UserUpdate(display_name="я" * 61)

    cleaned = UserUpdate(display_name=f"  Зураб{ZERO_WIDTH}   Шахбанов \n")

    assert cleaned.display_name == "Зураб Шахбанов"


def test_bio_keeps_paragraphs_but_collapses_the_rest() -> None:
    """«О себе» — абзацы читателя, а не полотно пустых строк."""
    value = UserUpdate(bio="Первая строка\n\n\n\nВторая строка")

    assert value.bio == "Первая строка\n\nВторая строка"


def test_avatar_from_a_foreign_host_is_refused() -> None:
    """Чужой адрес в аватаре — это счётчик посещений на чужих страницах.

    Аватар показывается рядом с каждым комментарием автора: подставив туда
    свой адрес, владелец профиля узнавал бы IP и браузер каждого, кто открыл
    ветку с его репликой.
    """
    with pytest.raises(ValidationError):
        UserUpdate(avatar_url="https://evil.example/pixel.png")
    # Своё хранилище, но чужая ветка: картинка к комментарию аватаром не станет.
    with pytest.raises(ValidationError):
        UserUpdate(avatar_url=f"{settings.s3_public_base_url}/uploads/2026/09/x.png")

    allowed = UserUpdate(avatar_url=f"{settings.s3_public_base_url}/avatars/2026/09/x.png")

    assert allowed.avatar_url is not None


def test_empty_patch_is_refused() -> None:
    """Пустая правка — ошибка клиента, а не запись без изменений."""
    with pytest.raises(ValidationError):
        UserUpdate()


async def test_stale_profile_edit_is_refused(session: AsyncSession, reader: User) -> None:
    """Правка поверх чужой не проходит.

    Кабинет открыт на телефоне и на ноутбуке одновременно чаще, чем кажется,
    и без сверки версии последнее сохранение молча затирало бы предыдущее.
    """
    service = UserService(session)
    stale = reader.updated_at - timedelta(minutes=5)

    await service.update_profile(reader, UserUpdate(display_name="Новое имя"))

    with pytest.raises(ConflictError):
        await service.update_profile(
            reader,
            UserUpdate(bio="Поверх чужой правки", if_unmodified_since=stale),
        )


async def test_profile_exposes_no_password_hash(client: AsyncClient, reader: User) -> None:
    """Наружу уходит факт наличия пароля, а не сам хеш."""
    response = await client.get(ME, headers=as_user(reader))

    assert response.status_code == 200
    body = response.json()
    assert "password_hash" not in body
    assert body["has_password"] is False
    assert body["email_verified"] is True


async def test_profile_requires_authentication(client: AsyncClient) -> None:
    """Гость кабинета не видит."""
    assert (await client.get(ME)).status_code == 401
    assert (await client.get(f"{API}/me/comments")).status_code == 401
    assert (await client.get(f"{API}/auth/sessions")).status_code == 401


def test_unknown_timezone_is_refused() -> None:
    """Пояс проверяется при сохранении, а не через неделю в задаче рассылки."""
    with pytest.raises(ValidationError):
        UserSettingsUpdate(timezone="Europe/Атлантида")

    assert UserSettingsUpdate(timezone="Asia/Tokyo").timezone == "Asia/Tokyo"


def test_settings_reject_unknown_fields() -> None:
    """Лишнее поле в теле — не «просто игнорируем».

    Молчаливое игнорирование неизвестных ключей — половина массового
    присвоения: клиент присылает `role`, сервер отвечает 200, и никто не
    замечает, что настройка не применилась.
    """
    with pytest.raises(ValidationError):
        UserSettingsUpdate(role="admin")


async def test_settings_are_partial(session: AsyncSession, reader: User) -> None:
    """Переданное меняется, остальное остаётся."""
    updated = await UserService(session).update_settings(
        reader,
        UserSettingsUpdate(email_digest=False, digest_hour=21),
    )

    assert updated.email_digest is False
    assert updated.digest_hour == 21
    assert updated.reply_notifications is True
