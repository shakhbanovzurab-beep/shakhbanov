"""Разбор ответа модели в блоки контракта.

Модель отдаёт один markdown-текст. Виджету нужен список блоков: код с
кнопкой запуска, формула для KaTeX, таблица, диаграмма, цитата. Здесь
происходит перевод одного в другое.

Разметку выбираем ту, которой модель и так владеет: огороженные блоки кода,
`$$` для формул, таблицы на палках, `>` для цитат. Собственный синтаксис
заведён только там, где markdown нечего предложить, — диаграмма приходит
JSON-ом внутри ограды ```chart. Всё, что распознать не удалось, остаётся
текстом: потерять кусок ответа хуже, чем показать его абзацем.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

from app.features.leo import labels
from app.features.leo.blocks import (
    RUNNABLE_LANGS,
    Block,
    ChartBlock,
    CodeBlock,
    MathBlock,
    QuoteBlock,
    TableBlock,
    TextBlock,
)
from app.shared.code_highlight import highlight_tokens
from app.shared.enums import Locale

# Ограда блока кода: ``` или ~~~, не менее трёх символов, с отступом до трёх.
_FENCE = re.compile(r"^(?P<indent> {0,3})(?P<mark>`{3,}|~{3,})\s*(?P<info>.*)$")
_TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_QUOTE = re.compile(r"^ {0,3}> ?")
_ATTRIBUTION = re.compile(
    r"^\s*(?:—|--|©)\s*(?P<author>[^,]+?)(?:\s*,\s*slug=(?P<slug>[\w-]+))?\s*$",
)
# Обёртки выносной формулы: доллары из markdown и скобки из LaTeX. Читатель
# и модель пишут то, к чему привыкли, а блок получается один и тот же.
_MATH_DELIMITERS = (("$$", "$$"), ("\\[", "\\]"))

# Информационная строка ограды: язык и, через пробел, заголовок блока.
_INFO = re.compile(r"^(?P<lang>[\w+.#-]*)\s*(?P<title>.*)$")

_CHART_FENCE = "chart"
_MATH_FENCE = "math"


def compose(answer: str, locale: Locale) -> list[Block]:
    """Собирает markdown-ответ модели в блоки контракта.

    Пустой ответ даёт пустой список — вызывающий сам решает, чем его заменить.
    """
    if not answer.strip():
        return []
    return [_finished(block, locale) for block, _ in _scan(_lines(answer))]


def _finished(block: Block, locale: Locale) -> Block:
    """Свои слова блока — на языке читателя.

    Разбор узнаёт конструкции и языка не знает; подпись под таблицей —
    «12 строк», «ещё 40 строк» — ставится здесь, когда язык известен.
    """
    if not isinstance(block, TableBlock):
        return block
    note = labels.rows(len(block.rows), locale) if block.rows else None
    return block.model_copy(update={"note": note}).truncated(locale)


def compose_stream(answer: str, locale: Locale) -> tuple[list[Block], str]:
    """Делит недописанный ответ на готовые блоки и незаконченный хвост.

    Разбор идёт слева направо, и блок становится окончательным только тогда,
    когда за ним началось что-то ещё. Поэтому готово всё, кроме последнего:
    он ещё растёт — в него дописывается строка кода или ряд таблицы.

    Хвост возвращается исходным текстом: его показывают как есть, пока он не
    дописан и не превратился в блок.
    """
    lines = _lines(answer)
    scanned = list(_scan(lines))
    if not scanned:
        return [], answer
    ready = [_finished(block, locale) for block, _ in scanned[:-1]]
    tail_start = scanned[-2][1] if len(scanned) > 1 else 0
    return ready, "\n".join(lines[tail_start:])


def _lines(answer: str) -> list[str]:
    """Строки ответа с нормализованными переводами."""
    return answer.replace("\r\n", "\n").split("\n")


def _scan(lines: list[str]) -> Iterator[tuple[Block, int]]:
    """Проходит текст сверху вниз, узнавая начало каждого блока.

    Вместе с блоком отдаётся номер строки, на которой он кончился: по нему
    потоковый разбор находит начало ещё не дописанного хвоста.
    """
    prose: list[str] = []
    index = 0

    while index < len(lines):
        block, consumed = _match(lines, index)
        if block is None:
            prose.append(lines[index])
            index += 1
            continue

        # Проза кончилась там, где началась разметка.
        for flushed in _flush(prose):
            yield flushed, index
        yield block, index + consumed
        index += consumed

    for flushed in _flush(prose):
        yield flushed, len(lines)


def _match(lines: list[str], index: int) -> tuple[Block | None, int]:
    """Пробует прочитать блок, начинающийся на строке `index`.

    Возвращает блок и число разобранных строк либо `None`, если строка —
    обычный текст. Порядок проверок важен: ограда объявляет себя явно и
    может содержать что угодно, поэтому она идёт первой.
    """
    for reader in (_read_fence, _read_math, _read_table, _read_quote):
        block, consumed = reader(lines, index)
        if block is not None:
            return block, consumed
    return None, 0


def _flush(prose: list[str]) -> Iterator[Block]:
    """Отдаёт накопленный текст блоком и очищает буфер."""
    text = "\n".join(prose).strip()
    prose.clear()
    if text:
        yield TextBlock(role="assistant", text=text)


# --- Огороженные блоки: код, диаграмма, формула с подписью ---


def _read_fence(lines: list[str], index: int) -> tuple[Block | None, int]:
    """Читает ```lang … ``` — код, диаграмму или формулу."""
    opening = _FENCE.match(lines[index])
    if opening is None:
        return None, 0

    mark = opening["mark"]
    body: list[str] = []
    cursor = index + 1
    while cursor < len(lines):
        closing = _FENCE.match(lines[cursor])
        if closing is not None and _closes(closing["mark"], mark, closing["info"]):
            cursor += 1
            break

        glued = _trailing_fence(lines[cursor], mark)
        if glued is not None:
            # Модель иногда дописывает закрывающую ограду в конец строки с
            # содержимым. По markdown это не ограда, но считать её обычным
            # текстом дороже: блок не закрывался бы, следующая открывающая
            # ограда сошла бы за закрывающую, и весь остаток ответа
            # перевернулся бы — проза в блоках кода, формулы в тексте.
            if glued:
                body.append(glued)
            cursor += 1
            break

        body.append(lines[cursor])
        cursor += 1

    info = _INFO.match(opening["info"].strip())
    lang = (info["lang"] if info else "").lower()
    title = (info["title"] if info else "").strip() or None
    code = "\n".join(body).strip("\n")
    consumed = cursor - index

    if lang == _CHART_FENCE:
        return _chart(code, title), consumed
    if lang == _MATH_FENCE:
        return MathBlock(latex=code.strip(), caption=title), consumed
    return (
        CodeBlock(
            lang=lang or "text",
            title=title,
            code=code,
            runnable=lang in RUNNABLE_LANGS,
            tokens=highlight_tokens(code, lang),
        ),
        consumed,
    )


def _closes(closing: str, opening: str, info: str) -> bool:
    """Закрывает ли ограда блок.

    Закрывающая — того же символа, не короче открывающей и без
    информационной строки: с языком после ограды объявляют новый блок, а не
    закрывают текущий. Иначе забытая закрывающая ограда утаскивала бы за
    собой весь остаток ответа.
    """
    return closing[0] == opening[0] and len(closing) >= len(opening) and not info.strip()


def _trailing_fence(line: str, mark: str) -> str | None:
    """Содержимое строки, у которой ограда дописана в конец, иначе `None`."""
    stripped = line.rstrip()
    run = len(stripped) - len(stripped.rstrip(mark[0]))
    if run < len(mark):
        return None
    return stripped[: len(stripped) - run].rstrip()


def _chart(payload: str, title: str | None) -> Block:
    """Разбирает JSON диаграммы.

    Модель ошибается в JSON, и тогда важно не потерять содержимое: сломанная
    полезная нагрузка возвращается блоком кода, а не молча исчезает.
    """
    try:
        raw: Any = json.loads(payload)
        if title and isinstance(raw, dict):
            raw.setdefault("title", title)
        return ChartBlock.model_validate(raw)
    except (json.JSONDecodeError, ValueError):
        return CodeBlock(lang="json", title=title, code=payload, runnable=False)


# --- Выносная формула ---


def _read_math(lines: list[str], index: int) -> tuple[Block | None, int]:
    """Читает выносную формулу — в одну строку или в несколько."""
    stripped = lines[index].strip()
    for opening, closing in _MATH_DELIMITERS:
        if stripped.startswith(opening):
            return _read_math_body(lines, index, opening, closing)
    return None, 0


def _read_math_body(
    lines: list[str],
    index: int,
    opening: str,
    closing: str,
) -> tuple[Block | None, int]:
    """Дочитывает формулу, начатую на строке `index`."""
    inline = lines[index].strip()[len(opening) :]
    if inline.endswith(closing) and len(inline) > len(closing):
        return MathBlock(latex=inline[: -len(closing)].strip()), 1

    body: list[str] = []
    cursor = index + 1
    while cursor < len(lines) and lines[cursor].strip() != closing:
        body.append(lines[cursor])
        cursor += 1
    if cursor == len(lines):
        # Закрывающей обёртки нет: это не формула, а обычный текст.
        return None, 0

    latex = "\n".join(body).strip()
    return (MathBlock(latex=latex) if latex else None), cursor - index + 1


# --- Таблица на палках ---


def _read_table(lines: list[str], index: int) -> tuple[Block | None, int]:
    """Читает markdown-таблицу: шапка, разделитель, строки."""
    if index + 1 >= len(lines):
        return None, 0
    if "|" not in lines[index] or not _TABLE_DIVIDER.match(lines[index + 1]):
        return None, 0

    columns = _cells(lines[index])
    if not columns:
        return None, 0

    rows: list[list[str | int | float | None]] = []
    cursor = index + 2
    while cursor < len(lines) and "|" in lines[cursor] and lines[cursor].strip():
        cells = _cells(lines[cursor])
        # Строку выравниваем по шапке: лишние ячейки отбрасываем, недостающие
        # добиваем пустыми — иначе таблица поехала бы по колонкам.
        rows.append([_typed(cells[i]) if i < len(cells) else None for i in range(len(columns))])
        cursor += 1

    return TableBlock(columns=columns, rows=rows), cursor - index


def _cells(line: str) -> list[str]:
    """Разбивает строку таблицы на ячейки, снимая крайние палки."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _typed(cell: str) -> str | int | float | None:
    """Приводит числовые ячейки к числам: по ним фронтенд выравнивает колонку."""
    if not cell or cell == "—":
        return None
    try:
        return int(cell)
    except ValueError:
        pass
    try:
        return float(cell.replace(",", "."))
    except ValueError:
        return cell


# --- Цитата ---


def _read_quote(lines: list[str], index: int) -> tuple[Block | None, int]:
    """Читает блок `>`.

    Последняя строка вида «— Автор» становится подписью, а необязательный
    хвост `, slug=…` — ссылкой на материал, откуда цитата взята.
    """
    if not _QUOTE.match(lines[index]):
        return None, 0

    body: list[str] = []
    cursor = index
    while cursor < len(lines) and _QUOTE.match(lines[cursor]):
        body.append(_QUOTE.sub("", lines[cursor]))
        cursor += 1

    author = slug = None
    while body and not body[-1].strip():
        body.pop()
    if len(body) > 1:
        attribution = _ATTRIBUTION.match(body[-1])
        if attribution is not None:
            author = attribution["author"].strip()
            slug = attribution["slug"]
            body.pop()

    text = "\n".join(body).strip()
    if not text:
        return None, cursor - index
    return QuoteBlock(text=text, author=author, source=slug), cursor - index
