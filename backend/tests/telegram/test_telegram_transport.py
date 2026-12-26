"""Telegram: транспорт — разметка, длина, тишина без настройки, сбои API."""

import json
import logging

import httpx
import pytest

from app.core import telegram
from app.core.config import settings
from app.core.logging import SecretRedactor


def test_quote_escapes_markup() -> None:
    """Чужой текст не имеет права стать разметкой сообщения."""
    assert telegram.quote("<b>Вася</b> & <a href='x'>ссылка</a>") == (
        "&lt;b&gt;Вася&lt;/b&gt; &amp; &lt;a href=&#x27;x&#x27;&gt;ссылка&lt;/a&gt;"
    )


def test_quote_shortens_long_text() -> None:
    """Комментарий на две тысячи знаков в уведомление не влезает и не должен."""
    quoted = telegram.quote("а" * 5000)

    assert len(quoted) == telegram.QUOTE_MAX_CHARS
    assert quoted.endswith("…")


async def test_unconfigured_channel_stays_silent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Пока бот не заведён, отправка молча пропускается — как письма без SMTP."""
    monkeypatch.setattr(settings, "telegram_bot_token", None)

    assert not telegram.is_configured()
    await telegram.send_now("что угодно")


async def test_message_goes_to_the_configured_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    """Сообщение уходит в Bot API с нужным чатом и без превью ссылок."""
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(
        telegram,
        "_shared_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    await telegram.send_now("<b>Привет</b>")

    assert len(sent) == 1
    # Токен живёт в пути запроса — отсюда и требование не логировать адрес.
    assert str(sent[0].url).endswith("/bot42:secret/sendMessage")
    body = json.loads(sent[0].read())
    assert body["chat_id"] == "-1002557959491"
    assert body["parse_mode"] == "HTML"
    # Превью развернуло бы ссылку на материал на пол-экрана.
    assert body["link_preview_options"] == {"is_disabled": True}


async def test_bot_api_failure_does_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    """Недоступный Telegram — не повод срывать запрос читателя."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "description": "chat not found"})

    monkeypatch.setattr(
        telegram,
        "_shared_client",
        lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )

    await telegram.send_now("сообщение")


def test_httpx_logger_is_guarded() -> None:
    """Токен чистится на логгере httpx, а не на обработчике.

    Первая выкатка это и показала: у API обработчик от structlog, у воркера
    свой от taskiq, и фильтр на обработчике приложения воркер не увидел —
    токен ушёл в журнал целиком. Запись обязана чиститься до того, как её
    возьмёт хоть один обработчик, чей бы он ни был.
    """
    guards = [f for f in logging.getLogger("httpx").filters if isinstance(f, SecretRedactor)]

    assert guards, "модуль обязан ставить чистку при импорте"
