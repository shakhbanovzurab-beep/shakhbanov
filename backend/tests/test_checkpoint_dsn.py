"""Строка подключения чекпоинтера: из asyncpg-формы приложения в libpq-форму.

Управляемая база требует шифрования, и приложение говорит asyncpg `ssl=require`.
psycopg такого параметра не знает — у libpq он `sslmode`, — и без перевода
чекпоинтер падал бы на первом подключении. Пределы сессии едут параметром
`options`, потому что роль из панели хостинга менять нельзя.
"""

from psycopg.conninfo import conninfo_to_dict

from app.core.config import APP_SESSION_LIMITS, Settings


def test_ssl_becomes_sslmode_and_ipv6_host_survives() -> None:
    settings = Settings(postgres_dsn="postgresql+asyncpg://u@[2001:db8::1]:5432/db?ssl=require")

    parsed = conninfo_to_dict(settings.checkpoint_dsn)

    assert parsed["host"] == "2001:db8::1"
    assert parsed["sslmode"] == "require"
    assert "ssl" not in parsed


def test_session_limits_arrive_as_separate_options() -> None:
    """Пробел в `options` — пробел, а не «+»: libpq в URI плюс не раскодирует."""
    settings = Settings(postgres_dsn="postgresql+asyncpg://u:p@postgres:5432/shakhbanov")

    options = conninfo_to_dict(settings.checkpoint_dsn)["options"]

    assert options.split(" -c ")[0].startswith("-c ")
    for name, value in APP_SESSION_LIMITS.items():
        assert f"{name}={value}" in options
    assert "+" not in options
