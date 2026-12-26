"""Инструменты Leo: чем агент добывает факты о блоге.

Каждый инструмент описан схемой для function calling и исполняется на сервере.
Агент не выдумывает содержание — он читает его этими вызовами.

Сессия базы передаётся в момент вызова, а не хранится в инструменте: когда
модель просит несколько инструментов сразу, они исполняются одновременно, а
одна AsyncSession одновременных операций не выдерживает. Каждому вызову нужна
своя, и выдаёт её тот, кто вызывает.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.commands import LeoCommand
from app.features.leo.i18n import Phrase, localized
from app.features.leo.page import PageContext
from app.shared.enums import Locale


def _schema(name: str, description: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Описание инструмента в формате OpenAI function calling.

    Общее для всех трёх видов: модель не делает разницы между тем, кто
    исполнит вызов — база, снимок страницы или браузер.
    """
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": parameters},
    }


@dataclass(frozen=True, slots=True)
class ToolResult:
    """Результат вызова: текст для модели и краткая сводка для трассировки."""

    content: str
    summary: str
    citations: list[dict[str, str]]


class Spoken:
    """Общее у всех инструментов: имя, описание и язык, на котором они говорят.

    Язык — свойство экземпляра, а не класса: набор инструментов собирается
    под обращение, и всё, что инструмент скажет — описание для модели,
    подпись шага, отказ, сводку, — он говорит на языке этого читателя.
    Умолчания нет намеренно: инструмент, собранный без языка, говорил бы
    по-русски с английским читателем, и заметить это было бы негде.
    """

    name: ClassVar[str]
    description: ClassVar[Phrase]
    parameters: ClassVar[dict[str, Any]]
    # Что показать читателю, пока инструмент работает: строка уходит в поток
    # до вызова и объясняет паузу.
    running_label: ClassVar[Phrase]
    # Инструменту нужен слаг, а его модель узнаёт только из поиска. Такие
    # инструменты не предлагаются на первом ходу: выбрать их всё равно не из
    # чего, а каждый предложенный инструмент модель обдумывает — и это время.
    needs_lookup: ClassVar[bool] = False

    def __init__(self, locale: Locale) -> None:
        self.locale = locale

    def schema(self) -> dict[str, Any]:
        """Описание инструмента в формате OpenAI function calling."""
        return _schema(
            self.name,
            self.description(self.locale),
            localized(self.parameters, self.locale),
        )

    def label(self) -> str:
        """Подпись шага, пока инструмент работает."""
        return self.running_label(self.locale)

    def say(self, phrase: Phrase, /, **values: object) -> str:
        """Фраза на языке читателя."""
        return phrase(self.locale, **values)

    def refuse(self, content: Phrase, summary: Phrase, /, **values: object) -> ToolResult:
        """Отказ без источников: текст для модели и сводка для шага."""
        return ToolResult(self.say(content, **values), self.say(summary, **values), [])


class Tool(Spoken, ABC):
    """Базовый инструмент агента."""

    # Свой потолок времени (§5). Значение по умолчанию берётся из настроек;
    # инструмент, которому нужно больше, объявляет своё — и объясняет почему.
    timeout_seconds: ClassVar[float] = settings.leo_tool_seconds

    @abstractmethod
    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Исполняет вызов и возвращает материал для модели."""


class PageTool(Spoken, ABC):
    """Инструмент, читающий снимок страницы.

    Базе он не нужен, браузеру — тоже: всё, что он рассказывает, приехало со
    снимком вместе с вопросом. Отдельный вид, а не `Tool` с необязательной
    сессией: у них разные источники истины, и путать их значит однажды
    отдать читателю состояние страницы, которое агент помнит с прошлой реплики.
    """

    @abstractmethod
    def read(self, page: "PageContext | None", arguments: dict[str, Any]) -> ToolResult:
        """Отвечает по снимку страницы."""


class ClientTool(Spoken, ABC):
    """Инструмент, который исполняет браузер, а не сервер.

    Возвращает либо команду — тогда граф останавливается и ждёт квитанции, —
    либо готовый отказ, если исполнять нечего: несуществующий блок незачем
    отправлять на ту сторону, чтобы услышать оттуда то же самое.
    """

    # Аргументы надо сверить с каталогом до команды: слаг, названный
    # моделью, может принадлежать другой языковой версии, и открывать его
    # браузеру нельзя. Таким инструментам узел даёт сессию базы.
    vets_catalogue: ClassVar[bool] = False

    async def vet(
        self,
        session: AsyncSession,
        arguments: dict[str, Any],
    ) -> "dict[str, Any] | ToolResult":
        """Сверяет аргументы с каталогом: исправленные аргументы или отказ."""
        del session
        return arguments

    @abstractmethod
    def build(
        self,
        page: "PageContext | None",
        arguments: dict[str, Any],
    ) -> "LeoCommand | ToolResult":
        """Собирает команду интерфейсу или отказывает, не беспокоя браузер."""


AnyTool = Tool | PageTool | ClientTool


def merged_schemas(
    *collections: Mapping[str, AnyTool],
    after_lookup: bool = True,
) -> list[dict[str, Any]]:
    """Описания всех инструментов, которые сейчас можно предложить модели.

    Три вида идут одним списком: модель не делает разницы между тем, кто
    исполнит вызов, — база, снимок страницы или браузер. Разницу делает граф.
    """
    # Обращение через экземпляр, а не через `type(tool)`: у объединения трёх
    # видов типизатор видит метакласс, а не общий набор полей.
    return [
        tool.schema()
        for collection in collections
        for tool in collection.values()
        if after_lookup or not tool.needs_lookup
    ]


def tool_schemas(toolbox: dict[str, Tool], *, after_lookup: bool = True) -> list[dict[str, Any]]:
    """Описания инструментов для передачи модели.

    На первом ходу отдаются только те, которыми можно воспользоваться сразу.
    Это не только логика, но и время: модель обдумывает каждый предложенный
    инструмент, и лишние в списке стоят читателю секунд ожидания.
    """
    return [tool.schema() for tool in toolbox.values() if after_lookup or not tool.needs_lookup]
