"""Выполнение кода из блоков Leo.

Здесь исполняется код, пришедший из диалога с читателем. Прямой `exec`
в процессе API означал бы удалённое выполнение произвольного кода с правами
приложения — вместе с доступом к базе, секретам и внутренней сети.

Поэтому исполнение вынесено за интерфейс `SandboxRunner`. По умолчанию
подключён `UnavailableRunner`: он честно отвечает, что песочница не
настроена, и ничего не запускает. Рабочий исполнитель подключается явно,
когда для него выделено изолированное окружение.
"""

import time
from abc import ABC, abstractmethod
from typing import Literal

from app.core.logging import get_logger
from app.features.leo.blocks import RunResponse

log = get_logger(__name__)

Language = Literal["python", "sql"]

# Таймауты из спецификации контракта.
TIMEOUTS: dict[Language, int] = {"python": 30, "sql": 10}
MEMORY_LIMIT_MB = 512
RUNS_PER_HOUR = 20


class SandboxRunner(ABC):
    """Исполнитель кода. Реализация решает, где и как код запускается."""

    @abstractmethod
    async def run(self, lang: Language, code: str) -> RunResponse:
        """Выполняет код и возвращает результат в формате контракта."""


class UnavailableRunner(SandboxRunner):
    """Заглушка по умолчанию: ничего не исполняет.

    Возвращает статус `unavailable` — фронтенд показывает его как обычную
    ошибку выполнения. Это осознанный отказ, а не недоделка: включать
    исполнение произвольного кода без изолированного окружения нельзя.
    """

    async def run(self, lang: Language, code: str) -> RunResponse:
        """Отказывает в выполнении и объясняет причину."""
        log.info("sandbox_unavailable", lang=lang, code_length=len(code))
        return RunResponse(
            status="unavailable",
            stdout=(
                "Песочница не настроена на этом стенде. "
                "Код можно скопировать и запустить у себя."
            ),
            elapsed_ms=0,
        )


class SandboxService:
    """Точка входа для эндпоинта запуска: лимиты и выбор исполнителя."""

    def __init__(self, runner: SandboxRunner | None = None) -> None:
        self._runner = runner or _default_runner()

    async def run(self, lang: Language, code: str) -> RunResponse:
        """Запускает код, замеряя фактическое время."""
        started = time.perf_counter()
        result = await self._runner.run(lang, code)
        elapsed = int((time.perf_counter() - started) * 1000)
        return result.model_copy(update={"elapsed_ms": result.elapsed_ms or elapsed})

    @staticmethod
    def limits() -> dict[str, str]:
        """Ограничения песочницы — их показывает админка."""
        return {
            "Таймаут Python": f"{TIMEOUTS['python']} с",
            "Таймаут SQL": f"{TIMEOUTS['sql']} с",
            "Память на запуск": f"{MEMORY_LIMIT_MB} МБ",
            "Запусков в час на пользователя": str(RUNS_PER_HOUR),
        }


def _default_runner() -> SandboxRunner:
    """Исполнитель по умолчанию.

    Пока не подключено изолированное окружение, возвращается заглушка:
    молчаливое исполнение кода в процессе API недопустимо.
    """
    return UnavailableRunner()


