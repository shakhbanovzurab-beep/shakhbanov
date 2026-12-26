"""Хеширование паролей и жизненный цикл JWT."""

import asyncio
import time
from uuid import uuid4

import pytest

from app.core.errors import AuthenticationError
from app.core.security import (
    TOKEN_VERSION_CLAIM,
    TokenType,
    create_token,
    decode_token,
    hash_password,
    verify_password,
    waste_password_time,
)

# Насколько сильно ветка «пользователь не найден» вправе отличаться по времени
# от ветки «пароль не тот». Всё, что больше, — оракул для перечисления адресов.
MAX_TIMING_RATIO = 3.0


async def test_password_roundtrip() -> None:
    hashed = await hash_password("правильный-пароль")
    assert hashed != "правильный-пароль"
    assert await verify_password("правильный-пароль", hashed)
    assert not await verify_password("другой-пароль", hashed)


async def test_same_password_hashes_differ() -> None:
    assert await hash_password("одинаковый") != await hash_password("одинаковый")


async def test_hashing_does_not_block_the_event_loop() -> None:
    """Проверка пароля уходит в поток и не останавливает цикл.

    Argon2id стоит десятков мегабайт и около ста миллисекунд. Вызванный прямо
    из корутины, он замораживает весь воркер: один вход задерживает все
    остальные запросы того же процесса, и это самый дешёвый способ положить
    сервис через неаутентифицированный эндпоинт.
    """
    ticks = 0

    async def heartbeat() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.005)
            ticks += 1

    beat = asyncio.create_task(heartbeat())
    try:
        await hash_password("пароль-для-проверки-цикла")
    finally:
        beat.cancel()
    assert ticks > 0, "событийный цикл стоял всё время хеширования"


async def test_missing_account_costs_the_same_as_wrong_password() -> None:
    """Ветка без пользователя тратит столько же времени, сколько с ним."""
    hashed = await hash_password("настоящий-пароль")

    started = time.perf_counter()
    await verify_password("неверный-пароль", hashed)
    real = time.perf_counter() - started

    started = time.perf_counter()
    await waste_password_time()
    fake = time.perf_counter() - started

    assert max(real, fake) / max(min(real, fake), 1e-6) < MAX_TIMING_RATIO


def test_token_roundtrip_preserves_subject() -> None:
    subject = uuid4()
    token = create_token(subject, TokenType.ACCESS, extra_claims={"role": "reader"})
    payload = decode_token(token, TokenType.ACCESS)
    assert payload["sub"] == str(subject)
    assert payload["role"] == "reader"


def test_token_type_is_enforced() -> None:
    token = create_token(uuid4(), TokenType.REFRESH)
    with pytest.raises(AuthenticationError) as exc:
        decode_token(token, TokenType.ACCESS)
    assert exc.value.code == "token_wrong_type"


def test_tampered_token_is_rejected() -> None:
    token = create_token(uuid4(), TokenType.ACCESS)
    head, payload, signature = token.split(".")
    with pytest.raises(AuthenticationError) as exc:
        decode_token(f"{head}.{payload}.{signature[:-2]}xy", TokenType.ACCESS)
    assert exc.value.code == "token_invalid"


def test_access_token_carries_session_version() -> None:
    """Версия сессий входит в токен: без неё отозвать access нечем."""
    token = create_token(uuid4(), TokenType.ACCESS, extra_claims={TOKEN_VERSION_CLAIM: 7})
    assert decode_token(token, TokenType.ACCESS)[TOKEN_VERSION_CLAIM] == 7


def test_each_token_has_unique_jti() -> None:
    subject = uuid4()
    first = decode_token(create_token(subject, TokenType.ACCESS), TokenType.ACCESS)
    second = decode_token(create_token(subject, TokenType.ACCESS), TokenType.ACCESS)
    assert first["jti"] != second["jti"]
