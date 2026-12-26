"""Отказ на старте вместо тихого запуска с небезопасными умолчаниями.

Потеря `.env` не была отказом: приложение поднималось, отвечало `/health`
двухсоткой и подписывало все токены строкой из репозитория. Подделать токен
администратора мог кто угодно, и в логе об этом не было ни строки.
"""

import pytest
from pydantic import ValidationError

from app.core.config import INSECURE_SECRET_KEY, MIN_SECRET_KEY_BYTES, Settings

GOOD_SECRET = "x" * MIN_SECRET_KEY_BYTES


def _settings(**overrides: object) -> Settings:
    """Настройки без чтения `.env`: тест задаёт всё сам."""
    base: dict[str, object] = {
        "environment": "production",
        "secret_key": GOOD_SECRET,
        "_env_file": None,
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def test_production_refuses_the_default_secret() -> None:
    """Умолчание из репозитория не должно подписывать чужие сессии."""
    with pytest.raises(ValidationError) as exc:
        _settings(secret_key=INSECURE_SECRET_KEY)

    assert "SECRET_KEY" in str(exc.value)


def test_production_refuses_a_short_secret() -> None:
    """HS256 берёт ключ как есть: короткий подбирается быстрее, чем истекает токен."""
    with pytest.raises(ValidationError) as exc:
        _settings(secret_key="слишком-короткий")

    assert "SECRET_KEY" in str(exc.value)


def test_production_refuses_revalidate_url_without_token() -> None:
    """Ручка сброса кэша без общего секрета открыта всей внутренней сети."""
    with pytest.raises(ValidationError) as exc:
        _settings(frontend_revalidate_url="http://web:3000/api/revalidate")

    assert "REVALIDATE_TOKEN" in str(exc.value)


def test_production_refuses_a_weak_admin_password() -> None:
    """Пароль администратора обязан быть настоящим, если он вообще задан."""
    with pytest.raises(ValidationError) as exc:
        _settings(admin_password="123")

    assert "ADMIN_PASSWORD" in str(exc.value)


def test_production_starts_with_a_proper_configuration() -> None:
    """Правильно настроенный прод поднимается без нареканий."""
    settings = _settings(
        frontend_revalidate_url="http://web:3000/api/revalidate",
        frontend_revalidate_token="общий-секрет-с-фронтендом",
        admin_password="Достаточно-Длинный-1!",
    )

    assert settings.is_production


def test_local_environment_is_left_alone() -> None:
    """Локальная разработка не обязана держать боевые секреты."""
    settings = _settings(environment="local", secret_key=INSECURE_SECRET_KEY)

    assert not settings.is_production


def test_indexing_is_denied_by_default() -> None:
    """Стенд не уходит в индекс из-за забытой настройки."""
    assert not _settings().indexing_allowed
