"""Структурное логирование через structlog с привязкой к трассировке."""

import logging
import re
import sys
from typing import Any, Final

import structlog
from opentelemetry import trace
from structlog.types import EventDict, Processor

from app.core.config import settings


def _add_otel_context(_: object, __: str, event_dict: EventDict) -> EventDict:
    """Подмешивает trace_id и span_id, чтобы логи склеивались с трассами."""
    span = trace.get_current_span()
    context = span.get_span_context()
    if context.is_valid:
        event_dict["trace_id"] = format(context.trace_id, "032x")
        event_dict["span_id"] = format(context.span_id, "016x")
    return event_dict


# Токен бота Telegram живёт в пути запроса — Bot API не принимает его иначе, —
# а httpx пишет полный адрес запроса на уровне INFO. Свой модуль адрес не
# логирует намеренно, но чужая библиотека выкладывала токен в журнал за него, и
# лог контейнера читают больше людей, чем `.env`. Чистим на выходе: там, где
# запись уже собрана, никакая новая библиотека не проскочит мимо.
_SECRETS: Final = re.compile(r"/bot\d+:[A-Za-z0-9_-]{20,}")
_MASK: Final = "/bot<скрыт>"


def _redact(value: object) -> object:
    """Возвращает значение без секрета — или его само, если секрета нет."""
    text = str(value)
    cleaned = _SECRETS.sub(_MASK, text)
    return cleaned if cleaned != text else value


class SecretRedactor(logging.Filter):
    """Вычищает секреты из записей журнала, включая чужие.

    Фильтр стоит на обработчике, а не на логгере httpx: так он покрывает и
    любую следующую библиотеку, которой придёт в голову записать адрес с
    секретом в пути.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Правит запись на месте и всегда пропускает её дальше."""
        if isinstance(record.msg, str):
            record.msg = _SECRETS.sub(_MASK, record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact(item) for item in record.args)
        elif isinstance(record.args, dict):
            record.args = {key: _redact(item) for key, item in record.args.items()}
        return True


def configure_logging() -> None:
    """Настраивает structlog один раз на старте процесса."""
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        _add_otel_context,
    ]
    # ensure_ascii=False: сообщения на русском должны читаться в логах
    # как есть, а не последовательностями \uXXXX.
    renderer: Processor = (
        structlog.processors.JSONRenderer(ensure_ascii=False)
        if settings.log_json
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    # Фабрика и процессоры должны быть из одного семейства: add_logger_name
    # читает `logger.name`, которого у PrintLogger нет. Идём через stdlib —
    # заодно в общий поток попадают логи uvicorn и SQLAlchemy.
    structlog.configure(
        processors=[
            *shared,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared,
    )
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactor())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level)

    # uvicorn ставит собственные обработчики: снимаем их, чтобы строки
    # не дублировались в двух форматах.
    for noisy in ("uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine.Engine"):
        noisy_logger = logging.getLogger(noisy)
        noisy_logger.handlers.clear()
        noisy_logger.propagate = True


def get_logger(name: str, **initial: Any) -> structlog.stdlib.BoundLogger:
    """Возвращает логгер слайса с предзаполненным контекстом."""
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger.bind(**initial) if initial else logger
