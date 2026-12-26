"""Подсветка кода на сервере: ограда статьи с нумерацией строк и токены для ответов Leo."""

import json
from collections.abc import Sequence
from functools import lru_cache

from markdown_it.common.utils import escapeHtml
from markdown_it.renderer import RendererHTML
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.token import STANDARD_TYPES, _TokenType
from pygments.util import ClassNotFound

# Подсветка и нумерация строк требуются макетом. Формат выводится на сервере:
# так код читается без JavaScript и не тянет подсветчик в бандл.
# nowrap=True отдаёт только раскрашенные фрагменты: обёртку строим сами,
# иначе markdown-it вложит таблицу Pygments внутрь своего <code>.
_formatter = HtmlFormatter(nowrap=True)


def highlight(code: str, language: str, _: object) -> str:
    """Раскрашивает блок кода и нумерует строки.

    Возвращает готовый `<pre>`: markdown-it отдаёт такую строку как есть,
    не оборачивая её повторно. Номера строк рисует CSS-счётчик, поэтому они
    не попадают в буфер при копировании кода.
    """
    try:
        lexer = get_lexer_by_name(language) if language else guess_lexer(code)
    except ClassNotFound:
        return ""  # markdown-it сам экранирует и выведет как есть

    highlighted = pygments_highlight(code, lexer, _formatter).rstrip("\n")
    # Строки склеиваются без перевода строки: .cl — блочный элемент, и лишний
    # \n внутри <pre> рисовал бы вторую пустую строку, удваивая интерлиньяж.
    lines = "".join(f'<span class="cl">{line}</span>' for line in highlighted.split("\n"))
    label = f' data-lang="{language}"' if language else ""
    return f'<pre class="codeblk"{label}><code>{lines}</code></pre>'


def _runnable_code(code: str, language: str) -> str:
    """Якорь блока кода с запуском.

    Подсветка уезжает токенами, а не разметкой: код должен остаться целым —
    его копируют и отправляют в песочницу, — а раскрасить его теми же
    классами фронтенд умеет сам. Это тот же формат, в котором приходят блоки
    кода Leo, и тот же компонент рисует оба.
    """
    props = json.dumps(
        {"lang": language, "code": code, "tokens": highlight_tokens(code, language)},
        ensure_ascii=False,
    )
    return (
        f'<div class="art-widget" data-widget="runnable-code"'
        f' data-props="{escapeHtml(props)}"></div>\n'
    )


def render_fence(
    self: RendererHTML,
    tokens: Sequence[Token],
    idx: int,
    options: OptionsDict,
    env: EnvType,
) -> str:
    """Ограда кода: обычная — подсветкой, помеченная `run` — якорем виджета.

    Правило переопределено целиком, а не через `highlight`. Причина в самом
    markdown-it: результат подсветки он отдаёт как есть, только если тот
    начинается с `<pre`, а иначе заворачивает его в `<pre><code>`. Якорь
    виджета оказывался внутри этой обёртки, фронтенд вырезал его оттуда — и
    на месте блока оставался пустой стилизованный `<pre>`.

    Запускать умеет только песочница Python: помечать `run` на SQL или bash
    значило бы нарисовать кнопку, которая ничего не делает.

    `self` объявлен как `RendererHTML`, а не как протокол: правило ставится
    в `add_render_rule`, который принимает любой вызываемый объект, а
    вызывается всегда конкретным отрисовщиком — тем самым, чью `fence` мы
    ниже и зовём для обычных блоков.
    """
    info = tokens[idx].info.strip().split()
    language = info[0] if info else ""
    if language == "python" and "run" in info[1:]:
        return _runnable_code(tokens[idx].content, language)
    return RendererHTML.fence(self, tokens, idx, options, env)


# Токен подсветки: класс Pygments и текст отрезка. Кортеж, а не модель:
# строка кода состоит из десятков токенов, а ответ Leo уходит потоком —
# имена полей в JSON весили бы больше самого кода.
CodeToken = tuple[str, str]


# Ответ пересобирается на каждом переводе строки, и один и тот же готовый блок
# кода подсвечивался бы заново десятки раз. Кэш сводит это к одному разбору.
_HIGHLIGHT_CACHE_SIZE = 256


def _token_class(token: _TokenType) -> str:
    """Короткий класс токена: k, s2, nf. Неизвестный тип поднимается к родителю."""
    ttype: _TokenType | None = token
    while ttype is not None:
        name = STANDARD_TYPES.get(ttype)
        if name:
            return name
        ttype = ttype.parent
    return ""


@lru_cache(maxsize=_HIGHLIGHT_CACHE_SIZE)
def _tokenize(language: str, code: str) -> tuple[tuple[CodeToken, ...], ...]:
    """Раскладывает код по строкам и токенам."""
    try:
        lexer = get_lexer_by_name(language)
    except ClassNotFound:
        return ()

    lines: list[list[CodeToken]] = [[]]
    for token, value in lexer.get_tokens(code):
        css = _token_class(token)
        for index, part in enumerate(value.split("\n")):
            if index:
                lines.append([])
            if part:
                lines[-1].append((css, part))

    # Лексер добавляет перевод строки в конце: пустая строка от него лишняя.
    while lines and not lines[-1]:
        lines.pop()
    return tuple(tuple(line) for line in lines)


def highlight_tokens(code: str, language: str) -> list[list[CodeToken]] | None:
    """Подсветка кода токенами, а не разметкой.

    Фронтенд раскрашивает их сам теми же классами, что и код в статьях, и при
    этом сохраняет исходный текст для копирования и запуска. Возвращает None,
    когда язык неизвестен: подсвечивать нечем, а показать код всё равно надо.
    """
    if not code.strip() or not language:
        return None
    lines = _tokenize(language, code)
    return [list(line) for line in lines] if lines else None
