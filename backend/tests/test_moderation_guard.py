"""Гардрейл: разбор вердикта, кэш и поведение при отказе провайдера."""

import asyncio
import json
import time
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.shared.moderation import ContentGuard, parse_verdict
from tests.search_fakes import FakeRedis


@pytest.fixture(autouse=True)
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Включает проверку: без ключа гардрейл честно отказывается работать."""
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "moderation_enabled", True)


def said(text: str) -> dict[str, Any]:
    """Тело ответа провайдера с одной строкой вердикта."""
    return {"choices": [{"message": {"content": text}}]}


def answering(text: str, *, status: int = 200) -> httpx.AsyncClient:
    """Клиент, отвечающий за провайдера заданной строкой вердикта."""
    def handler(_: httpx.Request) -> httpx.Response:
        if status != 200:
            return httpx.Response(status)
        return httpx.Response(200, json=said(text))

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def guard_with(client: httpx.AsyncClient, redis: FakeRedis | None = None) -> ContentGuard:
    return ContentGuard(client=client, redis=redis or FakeRedis())


# --- Разбор ответа ---------------------------------------------------------


def test_safe_answer_allows() -> None:
    verdict = parse_verdict("User Safety: safe")

    assert verdict is not None
    assert verdict.allowed
    assert verdict.checked


def test_unsafe_answer_blocks_with_human_reason() -> None:
    verdict = parse_verdict("User Safety: unsafe\nSafety Categories: Profanity, Harassment")

    assert verdict is not None
    assert verdict.blocked
    assert verdict.reason == "нецензурная лексика, оскорбления в адрес участников"


def test_unknown_category_still_gets_a_reason() -> None:
    """Модель вправе назвать категорию, которой нет в словаре."""
    verdict = parse_verdict("User Safety: unsafe\nSafety Categories: Quantum Rudeness")

    assert verdict is not None
    assert verdict.blocked
    assert verdict.reason == "нарушение правил обсуждения"


def test_repeated_categories_are_not_repeated_in_the_reason() -> None:
    answer = (
        "User Safety: unsafe\n"
        "Safety Categories: Other, Illegal Activity, Criminal Planning/Confessions"
    )

    verdict = parse_verdict(answer)

    assert verdict is not None
    assert verdict.reason.count("противоправных действий") == 1


def test_response_safety_line_is_ignored() -> None:
    """Строку про ответ ассистента модель дописывает по своему формату."""
    verdict = parse_verdict("User Safety: safe\nResponse Safety: unsafe")

    assert verdict is not None
    assert verdict.allowed


@pytest.mark.parametrize("answer", ["", "не знаю", "{}", "Safety Categories: Profanity"])
def test_unparsable_answer_yields_no_verdict(answer: str) -> None:
    assert parse_verdict(answer) is None


# --- Поведение клиента -----------------------------------------------------


async def test_blocked_text_is_reported_with_reason() -> None:
    guard = guard_with(answering("User Safety: unsafe\nSafety Categories: Threat"))

    verdict = await guard.inspect("приду и сломаю тебе ноги")

    assert verdict.blocked
    assert verdict.reason == "угрозы"


async def test_provider_failure_leaves_content_unchecked() -> None:
    """Отказ провайдера не выдаёт непроверенный текст за проверенный."""
    guard = guard_with(answering("", status=502))

    verdict = await guard.inspect("любой текст")

    assert not verdict.checked
    assert not verdict.blocked


async def test_slow_provider_gives_up_within_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Читатель ждёт вердикт целиком, а не каждую операцию по отдельности.

    Ответ, который капает медленно, ограничение httpx не обрывает: оно
    считается на чтение, а не на весь запрос. Проверяем именно общий бюджет.
    """
    monkeypatch.setattr(settings, "moderation_timeout_seconds", 0.05)

    async def crawling(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return httpx.Response(200, json=said("User Safety: unsafe"))

    guard = guard_with(httpx.AsyncClient(transport=httpx.MockTransport(crawling)))

    started = time.perf_counter()
    verdict = await guard.inspect("любой текст")

    assert not verdict.checked
    assert time.perf_counter() - started < 0.5


async def test_unparsable_answer_leaves_content_unchecked() -> None:
    guard = guard_with(answering("сегодня я побуду поэтом"))

    verdict = await guard.inspect("любой текст")

    assert not verdict.checked


async def test_disabled_moderation_reports_no_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "moderation_enabled", False)
    guard = guard_with(answering("User Safety: unsafe"))

    verdict = await guard.inspect("что угодно")

    assert not verdict.checked


async def test_verdict_is_cached_and_the_model_is_asked_once() -> None:
    """Один и тот же спам не оплачивается дважды."""
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=said("User Safety: unsafe\nSafety Categories: Other"))

    guard = guard_with(httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    first = await guard.inspect("одинаковый текст")
    second = await guard.inspect("одинаковый текст")

    assert calls == 1
    assert first.blocked
    assert second.blocked
    assert second.reason == first.reason


async def test_broken_cache_does_not_stop_moderation() -> None:
    guard = guard_with(
        answering("User Safety: unsafe\nSafety Categories: Profanity"),
        FakeRedis(fail=True),
    )

    verdict = await guard.inspect("текст")

    assert verdict.blocked


async def test_unchecked_verdict_is_not_cached() -> None:
    """Отсутствие вердикта запоминать нельзя: провайдер вернётся."""
    redis = FakeRedis()
    guard = guard_with(answering("", status=500), redis)

    await guard.inspect("текст")

    assert redis.values == {}


async def test_changing_the_model_invalidates_old_verdicts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    redis = FakeRedis()
    await guard_with(answering("User Safety: safe"), redis).inspect("текст")

    monkeypatch.setattr(settings, "moderation_model", "another/guard:free")
    guard = guard_with(answering("User Safety: unsafe\nSafety Categories: Profanity"), redis)

    assert (await guard.inspect("текст")).blocked


async def test_images_are_sent_to_the_model() -> None:
    """Картинка уходит в тот же запрос, что и текст, — одним ходом."""
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json=said("User Safety: safe"))

    guard = guard_with(httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    await guard.inspect("смотрите", ["https://cdn.example/a.png", "https://cdn.example/b.png"])

    parts = sent["messages"][0]["content"]
    assert [part["type"] for part in parts] == ["text", "image_url", "image_url"]
    assert sent["model"] == settings.moderation_model


async def test_reasoning_is_switched_off() -> None:
    """Размышления стоят секунд и вердикт не меняют."""
    sent: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json=said("User Safety: safe"))

    await guard_with(httpx.AsyncClient(transport=httpx.MockTransport(handler))).inspect("текст")

    assert sent["reasoning"] == {"enabled": False}
    assert sent["temperature"] == 0


async def test_empty_content_is_not_sent_anywhere() -> None:
    def handler(_: httpx.Request) -> httpx.Response:  # pragma: no cover — не должен вызваться
        raise AssertionError("пустой текст незачем показывать модели")

    guard = guard_with(httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    assert (await guard.inspect("   ")).allowed
