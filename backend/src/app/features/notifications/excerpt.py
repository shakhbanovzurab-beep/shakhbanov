"""Выдержка из чужого текста для строки ленты и push.

Отдельный модуль, а не часть сервиса: выдержку собирают и сервис ленты, и
отправка push, а сервис сам ставит push в очередь — общий помощник внутри
него замкнул бы импорт в кольцо.
"""

from typing import Final

# Длина выдержки из чужого текста в строке ленты.
EXCERPT_CHARS: Final = 160


def excerpt_of(text: str, limit: int = EXCERPT_CHARS) -> str:
    """Короткая выдержка из чужого текста: одна строка, обрезка по слову."""
    flat = " ".join(text.split())
    if len(flat) <= limit:
        return flat
    return f"{flat[: limit - 1].rstrip()}…"
