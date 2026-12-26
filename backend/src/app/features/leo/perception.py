"""Инструменты восприятия: что открыто у читателя.

Три источника, три вида инструмента. Снимок страницы приехал вместе с
вопросом — по нему отвечают `PageTool`, они здесь. Каталог данных и схема
набора лежат в базе — за ними идут обычные `Tool` (`data_tools.py`). Перейти
и подсветить умеет только браузер — это `ClientTool` (`navigation.py`), и его
работа заканчивается квитанцией оттуда.

Агент не пересказывает снимок дословно: модели нужен состав страницы и форма
результата, а не байты вывода. Полный вывод остаётся в браузере.

Снимок доезжает сюда уже приведённым к языку читателя (`page_locale.py`):
заголовок статьи взят из каталога, а не со страницы, и текст задания без
версии на языке читателя не пересказывается.
"""

from typing import Any, ClassVar

from app.features.leo import labels
from app.features.leo.i18n import QUOTED, Phrase
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.leo.targets import BLOCK_FIELD, missing_block
from app.features.leo.tools import PageTool, ToolResult
from app.shared.enums import Locale

NO_PAGE = Phrase(
    "Контекст страницы не приехал: что открыто у читателя, мне не видно.",
    "The page context did not arrive: I cannot see what the reader has open.",
)
PAGE_UNSEEN = Phrase("страницу не видно", "page not visible")
NO_BLOCKS = Phrase(
    "На этой странице интерактивных блоков нет.",
    "There are no interactive blocks on this page.",
)

_KIND: dict[Locale, dict[str, str]] = {
    Locale.RU: {"exercise": "задание", "notebook": "ноутбук", "console": "консоль"},
    Locale.EN: {"exercise": "exercise", "notebook": "notebook", "console": "console"},
}

_BLOCK_ID: dict[str, Any] = {
    "type": "object",
    "properties": {"block_id": BLOCK_FIELD},
    "required": ["block_id"],
}

NEVER_RUN = Phrase("не запускался", "never run")
CURRENT = Phrase(" ← текущий", " ← current")
DATASET = Phrase(", набор {dataset}", ", dataset {dataset}")
TASK = Phrase(" — задание «{title}»", ' — exercise "{title}"')
REQUIREMENTS = Phrase("Требования:", "Requirements:")


def _state_of(block: LabBlockSnapshot, locale: Locale) -> str:
    """Одна строка о том, на чём блок стоит сейчас."""
    if block.phase is not None:
        return block.phase
    if block.last_result is None:
        return NEVER_RUN(locale)
    return block.last_result.status


def _line(block: LabBlockSnapshot, locale: Locale, *, active: bool) -> str:
    """Строка блока для списка.

    Задание называется прямо в строке. Без этого список не отвечал на главный
    вопрос, с которым в него приходят, — где на странице задания, — и агент
    открывал блоки по очереди, чтобы выяснить это по одному. На практикуме из
    четырёх заданий среди десяти блоков так уходил весь запас ходов: шесть
    разведочных блоков он успевал прочитать, а решить не успевал ничего.
    """
    kind = _KIND[locale][block.kind]
    mark = CURRENT(locale) if active else ""
    dataset = DATASET(locale, dataset=block.dataset_id) if block.dataset_id else ""
    task = TASK(locale, title=block.exercise.title) if block.exercise is not None else ""
    return (
        f"- [{block.id}] {block.title or kind} "
        f"({kind}, {block.language}{dataset}): {_state_of(block, locale)}{task}{mark}"
    )


_HEAD = Phrase(
    "Блок [{id}] «{title}» — {kind}, язык {language}.",
    'Block [{id}] "{title}" — {kind}, language {language}.',
)
_STATE = Phrase("Состояние: {state}.", "State: {state}.")
_DATASET_LINE = Phrase("Набор данных: {dataset}.", "Dataset: {dataset}.")
_TASK_LINE = Phrase("Задание «{title}»: {statement}", 'Exercise "{title}": {statement}')
_CELLS = Phrase("Ячейки ({count}):", "Cells ({count}):")
_EMPTY = Phrase("(пусто)", "(empty)")
_CODE = Phrase("Код:", "Code:")
_NO_CODE = Phrase("Код: пусто.", "Code: empty.")
_LAST_RUN = Phrase("Последний запуск: {status}.", "Last run: {status}.")
_SHAPE = Phrase(
    "Форма результата: колонки {columns}; строк {rows}.",
    "Result shape: columns {columns}; rows {rows}.",
)
_OUTPUT = Phrase("Вывод:", "Output:")
_ERROR = Phrase("Ошибка: {error}", "Error: {error}")


def _describe(block: LabBlockSnapshot, locale: Locale) -> str:
    """Подробный разбор одного блока — с кодом, ячейками и итогом запуска."""
    kind = _KIND[locale][block.kind]
    parts = [
        _HEAD(locale, id=block.id, title=block.title, kind=kind, language=block.language),
        _STATE(locale, state=_state_of(block, locale)),
    ]
    if block.dataset_id:
        parts.append(_DATASET_LINE(locale, dataset=block.dataset_id))
    if block.exercise is not None:
        exercise = block.exercise
        parts.append(_TASK_LINE(locale, title=exercise.title, statement=exercise.statement))
        if exercise.requirements:
            listed = "\n".join(f"  — {item}" for item in exercise.requirements)
            parts.append(f"{REQUIREMENTS(locale)}\n{listed}")
    if block.cells:
        cells = "\n".join(
            f"  [{cell.id}] {cell.kind}: {cell.source or _EMPTY(locale)}" for cell in block.cells
        )
        parts.append(f"{_CELLS(locale, count=len(block.cells))}\n{cells}")
    elif block.code:
        parts.append(f"{_CODE(locale)}\n{block.code}")
    else:
        parts.append(_NO_CODE(locale))

    result = block.last_result
    if result is not None:
        parts.append(_LAST_RUN(locale, status=result.status))
        if result.columns:
            parts.append(_SHAPE(locale, columns=", ".join(result.columns), rows=result.row_count))
        if result.preview:
            parts.append(f"{_OUTPUT(locale)}\n{result.preview}")
        if result.error:
            parts.append(_ERROR(locale, error=result.error))
    return "\n".join(parts)


_ROUTE = Phrase("Маршрут: {route}", "Route: {route}")
_ARTICLE = Phrase("Статья: «{title}» (slug={slug})", 'Post: "{title}" (slug={slug})')
_SERIES = Phrase("Серия: {series}", "Series: {series}")
_COURSE = Phrase("Курс: {course}", "Course: {course}")
_SELECTION = Phrase(
    "Читатель выделил на странице: «{text}»", 'The reader selected on the page: "{text}"'
)
_BLOCK_COUNT = Phrase("Интерактивных блоков: {count}", "Interactive blocks: {count}")


class PageContextTool(PageTool):
    """Что вообще открыто у читателя."""

    name = "get_page_context"
    running_label = Phrase("Смотрю, что открыто…", "Looking at what is open…")
    description = Phrase(
        "Узнать, что читатель видит прямо сейчас: маршрут, статья, серия, "
        "интерактивные блоки страницы и то, с каким из них он работал последним. "
        "Вызывай первым, когда вопрос про «это», «здесь», «на странице».",
        "Find out what the reader sees right now: the route, the post, the series, the "
        "page's interactive blocks and which one they worked with last. Call it first when "
        'the question is about "this", "here", "on the page".',
    )
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}, "required": []}

    def read(self, page: PageContext | None, arguments: dict[str, Any]) -> ToolResult:
        """Пересказывает снимок страницы."""
        del arguments
        if page is None:
            return self.refuse(NO_PAGE, PAGE_UNSEEN)

        parts = [self.say(_ROUTE, route=page.route)]
        if page.article_slug:
            title = page.article_title or page.article_slug
            parts.append(self.say(_ARTICLE, title=title, slug=page.article_slug))
        if page.series_slug:
            parts.append(self.say(_SERIES, series=page.series_slug))
        if page.course:
            parts.append(self.say(_COURSE, course=page.course))
        if page.selection:
            parts.append(self.say(_SELECTION, text=page.selection))

        if not page.blocks:
            parts.append(self.say(NO_BLOCKS))
        else:
            active = page.active
            parts.append(self.say(_BLOCK_COUNT, count=len(page.blocks)))
            parts.extend(
                _line(block, self.locale, active=active is not None and block.id == active.id)
                for block in page.blocks
            )
        summary = f"{page.route} — {labels.blocks(len(page.blocks), self.locale)}"
        return ToolResult("\n".join(parts), summary, [])


class ListBlocksTool(PageTool):
    """Список интерактивных блоков страницы."""

    name = "list_blocks"
    running_label = Phrase("Перечисляю блоки…", "Listing the blocks…")
    description = Phrase(
        "Перечислить интерактивные блоки страницы: вид, язык, набор данных и "
        "состояние каждого. Нужен, чтобы выбрать, о каком блоке идёт речь.",
        "List the page's interactive blocks: kind, language, dataset and state of each. "
        "Needed to pick which block the conversation is about.",
    )
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}, "required": []}

    def read(self, page: PageContext | None, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт блоки строками."""
        del arguments
        if page is None:
            return self.refuse(NO_PAGE, PAGE_UNSEEN)
        if not page.blocks:
            return self.refuse(NO_BLOCKS, Phrase("блоков нет", "no blocks"))

        active = page.active
        lines = [
            _line(block, self.locale, active=active is not None and block.id == active.id)
            for block in page.blocks
        ]
        return ToolResult("\n".join(lines), labels.blocks(len(page.blocks), self.locale), [])


class GetBlockTool(PageTool):
    """Один блок целиком."""

    name = "get_block"
    running_label = Phrase("Читаю блок…", "Reading the block…")
    description = Phrase(
        "Прочитать блок целиком: условие задания, код, ячейки и итог последнего "
        "запуска. Вызывай перед тем, как рассуждать о содержимом блока.",
        "Read a block in full: the exercise statement, code, cells and the result of the "
        "last run. Call it before reasoning about the block's contents.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ID

    def read(self, page: PageContext | None, arguments: dict[str, Any]) -> ToolResult:
        """Разбирает один блок подробно."""
        if page is None:
            return self.refuse(NO_PAGE, PAGE_UNSEEN)
        block_id = str(arguments.get("block_id", "")).strip()
        block = page.block(block_id) or (page.active if not block_id else None)
        if block is None:
            return missing_block(page, block_id, self.locale)
        return ToolResult(
            _describe(block, self.locale),
            self.say(QUOTED, text=block.title or block.id),
            [],
        )


class GetExerciseTool(PageTool):
    """Условие задания из блока.

    Источник — снимок страницы: задания живут во фронтенде и в базу ещё не
    переехали. Когда переедут, у инструмента появится второй источник, а форма
    ответа не изменится.
    """

    name = "get_exercise"
    running_label = Phrase("Читаю условие…", "Reading the statement…")
    description = Phrase(
        "Прочитать условие задания и его требования по идентификатору блока. "
        "Требования — это то, по чему решение будет проверяться.",
        "Read an exercise statement and its requirements by block identifier. The "
        "requirements are what the solution will be checked against.",
    )
    parameters: ClassVar[dict[str, Any]] = _BLOCK_ID

    def read(self, page: PageContext | None, arguments: dict[str, Any]) -> ToolResult:
        """Отдаёт условие и требования."""
        if page is None:
            return self.refuse(NO_PAGE, PAGE_UNSEEN)
        block_id = str(arguments.get("block_id", "")).strip()
        block = page.block(block_id) or (page.active if not block_id else None)
        if block is None or block.exercise is None:
            return self.refuse(
                Phrase(
                    "У блока «{block}» задания нет — это свободная среда.",
                    'Block "{block}" has no exercise — it is a free environment.',
                ),
                Phrase("«{block}» — это не задание", '"{block}" is not an exercise'),
                block=block_id,
            )

        exercise = block.exercise
        listed = "\n".join(f"— {item}" for item in exercise.requirements)
        body = f"{self.say(QUOTED, text=exercise.title)}\n{exercise.statement}"
        return ToolResult(
            f"{body}\n\n{self.say(REQUIREMENTS)}\n{listed}" if listed else body,
            self.say(QUOTED, text=exercise.title),
            [],
        )


def build_page_tools(locale: Locale) -> dict[str, PageTool]:
    """Инструменты, отвечающие по снимку страницы."""
    tools: list[PageTool] = [
        PageContextTool(locale),
        ListBlocksTool(locale),
        GetBlockTool(locale),
        GetExerciseTool(locale),
    ]
    return {tool.name: tool for tool in tools}
