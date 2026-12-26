"""Настройка структурного логирования.

Тесты вызывают configure_logging по-настоящему: рассогласование фабрики
логгеров и процессоров проявляется только при первой реальной записи.
"""

import json
import logging
from io import StringIO

import httpx
import pytest
import structlog

from app.core.config import settings
from app.core.logging import SecretRedactor, configure_logging, get_logger


@pytest.fixture(autouse=True)
def _restore_logging() -> None:
    """Возвращает конфигурацию структлога после каждого теста."""
    yield
    structlog.reset_defaults()
    logging.getLogger().handlers.clear()


def capture(monkeypatch: pytest.MonkeyPatch) -> StringIO:
    """Перенаправляет вывод логов в буфер."""
    buffer = StringIO()
    configure_logging()
    root = logging.getLogger()
    root.handlers[0].stream = buffer  # type: ignore[attr-defined]
    monkeypatch.setattr(settings, "log_json", True)
    return buffer


def test_logging_configures_without_error() -> None:
    configure_logging()

    get_logger(__name__).info("smoke_test", value=1)


def test_log_line_is_json_with_context(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = capture(monkeypatch)

    get_logger("app.test").info("event_happened", user="zurab", count=3)

    payload = json.loads(buffer.getvalue().strip().splitlines()[-1])
    assert payload["event"] == "event_happened"
    assert payload["user"] == "zurab"
    assert payload["count"] == 3
    assert payload["level"] == "info"


def test_logger_name_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    """Именно здесь ломалась связка PrintLogger и add_logger_name."""
    buffer = capture(monkeypatch)

    get_logger("app.features.posts").warning("slow_query")

    payload = json.loads(buffer.getvalue().strip().splitlines()[-1])
    assert payload["logger"] == "app.features.posts"


def test_bound_context_survives(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = capture(monkeypatch)

    get_logger("app.test", request_id="abc").info("bound")

    payload = json.loads(buffer.getvalue().strip().splitlines()[-1])
    assert payload["request_id"] == "abc"


def test_timestamp_is_iso_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = capture(monkeypatch)

    get_logger("app.test").info("timed")

    payload = json.loads(buffer.getvalue().strip().splitlines()[-1])
    assert payload["timestamp"].endswith("Z")


def test_exception_is_rendered(monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = capture(monkeypatch)

    try:
        raise ValueError("сломалось")
    except ValueError:
        get_logger("app.test").exception("failed")

    output = buffer.getvalue()
    assert "ValueError" in output
    assert "сломалось" in output


def test_stdlib_logs_flow_through_same_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    """Логи uvicorn и SQLAlchemy должны попадать в общий поток."""
    buffer = capture(monkeypatch)

    logging.getLogger("uvicorn.error").warning("порт занят")

    assert "порт занят" in buffer.getvalue()


def test_bot_token_never_reaches_the_journal() -> None:
    """Токен бота Telegram не попадает в журнал даже из чужой библиотеки.

    httpx пишет полный адрес запроса на уровне INFO, а Bot API принимает токен
    только в пути — свой модуль адрес не логирует, но библиотека выкладывала
    его за нас. Лог контейнера читают больше людей, чем `.env`.
    """
    redactor = SecretRedactor()
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg='HTTP Request: %s %s "%s %d %s"',
        args=(
            "POST",
            httpx.URL("https://api.telegram.org/bot8442351840:AAGdxQbXvzRAwRYJTDcHoZ/sendMessage"),
            "HTTP/1.1",
            200,
            "OK",
        ),
        exc_info=None,
    )

    assert redactor.filter(record)
    rendered = record.getMessage()
    assert "AAGdxQbXvzRAwRYJTDcHoZ" not in rendered
    assert "/bot<скрыт>/sendMessage" in rendered
    # Остальные части записи целы: чистка не должна съедать смысл строки.
    assert "api.telegram.org" in rendered
    assert "200" in rendered


def test_redactor_leaves_ordinary_records_alone() -> None:
    """Обычная запись проходит фильтр без изменений."""
    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="HTTP Request: %s %s",
        args=("GET", httpx.URL("https://api.openrouter.ai/v1/models")),
        exc_info=None,
    )

    assert SecretRedactor().filter(record)
    assert record.getMessage() == "HTTP Request: GET https://api.openrouter.ai/v1/models"
