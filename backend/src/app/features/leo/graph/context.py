"""Зависимости узлов графа.

Всё, что нельзя положить в чекпоинт, лежит здесь: сессия базы, клиент модели,
набор инструментов, диалог. LangGraph передаёт это узлам через `Runtime`, минуя
состояние, — поэтому сериализовать соединение с базой никто не пытается.

Здесь же секундомер обращения: длительность попадает в итог, а замерять её
узлу `respond` больше не по чему — он не знает, когда всё началось.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.leo.i18n import Phrase
from app.features.leo.llm import OpenRouterClient
from app.features.leo.models import Conversation
from app.features.leo.tools import ClientTool, PageTool, Tool
from app.shared.enums import Locale


@dataclass(slots=True)
class LeoContext:
    """Runtime-зависимости одного обращения к агенту."""

    session: AsyncSession
    llm: OpenRouterClient
    locale: Locale
    toolbox: dict[str, Tool]
    conversation: Conversation
    started: float
    # Инструменты, отвечающие по снимку страницы, и те, что исполняет браузер.
    # Держатся отдельно от `toolbox` не для красоты: у них разные источники
    # истины и разные узлы-исполнители, и одна общая карта заставляла бы
    # каждого спрашивать «а этот какой».
    page_tools: dict[str, PageTool] = field(default_factory=dict)
    client_tools: dict[str, ClientTool] = field(default_factory=dict)
    sessions: async_sessionmaker[AsyncSession] | None = None
    # Замок нужен только когда фабрика не задана и инструменты делят сессию
    # агента: одна AsyncSession параллельных операций не выдерживает.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def running_label(self, name: str) -> str:
        """Что показать читателю, пока работает инструмент с этим именем.

        Ищет по всем трём наборам: читателю всё равно, кто исполнит вызов, ему
        важно, что пауза объяснена. Неизвестный инструмент называет себя сам —
        промолчать хуже, чем показать техническое имя.
        """
        for collection in (self.toolbox, self.page_tools, self.client_tools):
            tool = collection.get(name)
            if tool is not None:
                return tool.label()
        return name

    @property
    def thinking_label(self) -> str:
        """Строка состояния на время размышлений модели."""
        return "Думаю…" if self.locale == Locale.RU else "Thinking…"

    @property
    def fallback_answer(self) -> str:
        """Что сказать, когда собрать ответ не вышло."""
        return (
            "Не удалось собрать ответ по материалам блога."
            if self.locale == Locale.RU
            else "I could not assemble an answer from the blog."
        )

    def say(self, phrase: Phrase, /, **values: object) -> str:
        """Фраза узла на языке обращения."""
        return phrase(self.locale, **values)

    @asynccontextmanager
    async def tool_session(self) -> AsyncIterator[AsyncSession]:
        """Сессия под один вызов инструмента.

        С фабрикой каждый вызов получает собственную сессию и они идут
        одновременно. Без неё вызовы делят сессию агента, и замок разводит их
        по очереди: это медленнее, но не ломает соединение.
        """
        if self.sessions is None:
            async with self.lock:
                yield self.session
        else:
            async with self.sessions() as session:
                yield session
