"""Как инструмент находит блок, к которому его позвали.

Общее для всех, кто действует на странице: руки правят и запускают, осмотр
читает и спрашивает ядро, — но и тем и другим сперва нужен блок, а его надо
либо найти в снимке, либо честно отказать. Держать этот разбор в двух местах
значило бы разойтись в формулировках отказа, а читатель видит именно их.

Отказ здесь дешевле отказа с той стороны: чего нет в снимке страницы, того нет
и в браузере, и гонять команду туда ради того же ответа незачем.
"""

from typing import Any

from app.features.leo.i18n import Phrase
from app.features.leo.page import LabBlockSnapshot, PageContext
from app.features.leo.tools import ToolResult
from app.shared.enums import Locale

NO_PAGE = Phrase(
    "Контекст страницы не приехал: блоков, с которыми можно работать, мне не видно.",
    "The page context did not arrive: I cannot see any blocks to work with.",
)
PAGE_UNSEEN = Phrase("страницу не видно", "page not visible")
NONE_THERE = Phrase("их нет", "none")
NO_SUCH_BLOCK = Phrase(
    "Блока «{block}» на странице нет. Есть: {known}.",
    'There is no block "{block}" on the page. There are: {known}.',
)
NO_SUCH_BLOCK_STEP = Phrase("«{block}» — такого блока нет", '"{block}" — no such block')

BLOCK_FIELD: dict[str, Any] = {
    "type": "string",
    "description": Phrase("Идентификатор блока со страницы", "Block identifier from the page"),
}


def _refusal(locale: Locale, content: Phrase, summary: Phrase, **values: object) -> ToolResult:
    """Отказ на языке читателя."""
    return ToolResult(content(locale, **values), summary(locale, **values), [])


def missing_block(page: PageContext, block_id: str, locale: Locale) -> ToolResult:
    """Отказ «такого блока нет» вместе с перечнем тех, что есть."""
    known = ", ".join(item.id for item in page.blocks) or NONE_THERE(locale)
    return _refusal(locale, NO_SUCH_BLOCK, NO_SUCH_BLOCK_STEP, block=block_id, known=known)


def target(
    page: PageContext | None,
    arguments: dict[str, Any],
    locale: Locale,
) -> LabBlockSnapshot | ToolResult:
    """Блок, к которому относится команда, либо готовый отказ.

    Без указания блока берётся текущий: «запусти» без уточнений относится к
    тому, с которым читатель только что работал.
    """
    if page is None:
        return _refusal(locale, NO_PAGE, PAGE_UNSEEN)

    block_id = str(arguments.get("block_id", "")).strip()
    found = page.block(block_id) if block_id else page.active
    if found is None:
        return missing_block(page, block_id, locale)
    return found


def notebook(
    page: PageContext | None,
    arguments: dict[str, Any],
    locale: Locale,
) -> LabBlockSnapshot | ToolResult:
    """Блок с ячейками и ядром, либо готовый отказ.

    Ячейки, порядок и ядро есть только у ноутбука. У задания и консоли их нет,
    и посылать туда такую команду незачем — снимок страницы уже здесь.
    """
    block = target(page, arguments, locale)
    if isinstance(block, ToolResult):
        return block
    if block.kind != "notebook":
        return _refusal(
            locale,
            Phrase(
                "Блок «{title}» — это {kind}, ячеек и ядра у него нет.",
                'Block "{title}" is a {kind}; it has no cells and no kernel.',
            ),
            Phrase("«{title}» — это не ноутбук", '"{title}" is not a notebook'),
            title=block.title or block.id,
            kind=block.kind,
        )
    return block


def cell_absent(block: LabBlockSnapshot, cell_id: str, locale: Locale) -> ToolResult | None:
    """Отказ, если такой ячейки в блоке нет."""
    if any(cell.id == cell_id for cell in block.cells):
        return None
    known = ", ".join(cell.id for cell in block.cells) or NONE_THERE(locale)
    return _refusal(
        locale,
        Phrase(
            "Ячейки «{cell}» в блоке «{title}» нет. Есть: {known}.",
            'Block "{title}" has no cell "{cell}". There are: {known}.',
        ),
        Phrase("«{cell}» — такой ячейки нет", '"{cell}" — no such cell'),
        cell=cell_id,
        title=block.title or block.id,
        known=known,
    )
