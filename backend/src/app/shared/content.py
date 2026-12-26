"""Разбор Markdown: HTML, оглавление и контентные признаки для RecSys."""

import re
from dataclasses import dataclass
from typing import Any, Final

import nh3
from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from mdit_py_plugins.container import container_plugin
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from slugify import slugify

from app.shared.code_highlight import highlight, render_fence
from app.shared.enums import Locale
from app.shared.segmentation import Segment, segment_article
from app.shared.widget_markup import render_widget

_WORDS_PER_MINUTE = 180


_MAX_DIFFICULTY = 5


_MIN_DIFFICULTY = 1


# Разрешённая разметка тела материала.
#
# Сырой HTML в тексте статьи допустим и иногда нужен — но «допустим» не значит
# «любой». Раньше `commonmark` включал `html=True`, и разобранный HTML уходил
# на фронтенд прямо в `dangerouslySetInnerHTML`. `<script>` через innerHTML не
# исполняется, а `<img onerror>`, `<svg onload>` и `<iframe srcdoc>` —
# исполняются: автор, то есть роль с наименьшим доверием в редакции, получал
# постоянное выполнение кода в браузере каждого читателя и администратора.
#
# Здесь перечислено то, из чего состоит вёрстка материала: проза, заголовки,
# таблицы, код с подсветкой Pygments, формулы для KaTeX и якорь виджета.
# Обработчики событий и любые не перечисленные атрибуты вырезаются.
_ARTICLE_TAGS: Final[set[str]] = {
    "a",
    "abbr",
    "b",
    "blockquote",
    "br",
    "caption",
    "cite",
    "code",
    "col",
    "colgroup",
    "dd",
    "del",
    "details",
    "div",
    "dl",
    "dt",
    "em",
    "figcaption",
    "figure",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "img",
    "input",
    "ins",
    "kbd",
    "li",
    "mark",
    "ol",
    "p",
    "picture",
    "pre",
    "q",
    "s",
    "samp",
    "section",
    "small",
    "source",
    "span",
    "strong",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "time",
    "tr",
    "u",
    "ul",
    "var",
}


_ARTICLE_ATTRS: Final[dict[str, set[str]]] = {
    "*": {"class", "id", "title", "dir", "lang"},
    "a": {"href", "rel", "target", "name"},
    "img": {"src", "srcset", "alt", "width", "height", "loading", "decoding", "sizes"},
    "source": {"src", "srcset", "type", "media", "sizes"},
    "col": {"span"},
    "colgroup": {"span"},
    "td": {"colspan", "rowspan", "align"},
    "th": {"colspan", "rowspan", "align", "scope"},
    "time": {"datetime"},
    # Единственный `input`, который вообще может появиться в материале, —
    # флажок списка задач. Набор атрибутов закрыт намеренно: без `name`,
    # `value` и `formaction` поле не отправляет ничего и никуда, а обработчики
    # событий не пережили бы очистку в любом случае.
    "input": {"type", "checked", "disabled"},
    "ol": {"start", "reversed", "type"},
    "pre": {"data-lang"},
    # Номер предложения. Ставится не автором, а разбором текста, и содержит
    # только цифры; читатель по нему прыгает в озвучке и возвращается к месту,
    # где бросил чтение. Без записи в этом списке очистка вырезала бы пометки
    # из каждого материала, прошедшего через неё повторно.
    "span": {"data-s", "data-s-part"},
    # Якорь виджета: имя и параметры читает React на фронтенде. Оба значения
    # уже экранированы рендерером и проверены шаблоном имени.
    "div": {"data-widget", "data-props"},
}


# Схемы ссылок. `javascript:` и `data:` в этот набор не входят, поэтому
# `<a href="javascript:...">` не переживает очистку.
_ARTICLE_SCHEMES: Final[set[str]] = {"http", "https", "mailto", "tel"}


# Текст материалов пишет редакция: сырой HTML в нём допустим и иногда нужен.
# dollarmath оставляет формулы неразобранными в <span|div class="math">:
# KaTeX живёт на фронтенде, и разметку из него собирает уже он.
_md = (
    MarkdownIt(
        "commonmark",
        {"linkify": True, "typographer": True, "highlight": highlight},
    )
    .enable(["table", "strikethrough", "linkify"])
    .use(dollarmath_plugin, double_inline=True)
    .use(container_plugin, "widget", render=render_widget)
    # Списки задач нужны инструкциям: проверочный чек-лист в конце руководства
    # по развёртыванию читатель проходит по пунктам вместе с сервером.
    # `enabled=True` снимает с полей `disabled`, то есть отметку можно
    # поставить прямо в статье. Состояние никуда не сохраняется и живёт до
    # перезагрузки страницы — это отметка о ходе работы, а не данные.
    .use(tasklists_plugin, enabled=True)
)


# Ограда кода: своё правило вместо `highlight` — см. `render_fence`. Отдельной
# строкой, а не в цепочке: `add_render_rule` ничего не возвращает.
_md.add_render_rule("fence", render_fence)


# Комментарии приходят от посетителей. html=False заставляет markdown-it
# экранировать любой сырой HTML, закрывая хранимый XSS через <script> и
# обработчики событий в атрибутах. Пресет commonmark включает html=True,
# поэтому опция выставляется явно.
_user_md = MarkdownIt(
    "zero",
    {"html": False, "linkify": True, "typographer": False},
).enable(
    [
        "emphasis",
        "strikethrough",
        "link",
        "linkify",
        "list",
        "blockquote",
        "fence",
        "code",
        "heading",
        "newline",
        "escape",
        "backticks",
        "paragraph",
    ],
)

# Самый крупный заголовок комментария. Без правила `heading` редактор
# предлагал заголовки, а разбор оставлял «# Спасибо!» текстом с решёткой.
_COMMENT_HEADING_MAX: Final[int] = 4


def _demote_headings(state: StateCore) -> None:
    """Опускает заголовки комментария на ступень: `#` становится `<h2>`.

    У страницы обсуждения свой `<h1>` «Комментарии», и заголовок первого
    уровня в тексте читателя дал бы ей второй — структура страницы, которую
    читают поисковик и читалка экрана, принадлежит сайту, а не комментарию.
    """
    for token in state.tokens:
        if token.type in {"heading_open", "heading_close"}:
            token.tag = f"h{min(int(token.tag[1:]) + 1, _COMMENT_HEADING_MAX)}"


_user_md.core.ruler.push("demote_headings", _demote_headings)


# Разрешённая разметка комментария. Совпадает с тем, что умеет породить
# `_user_md`, и с закрытым списком клиентского очистителя.
_COMMENT_TAGS: Final[set[str]] = {
    "p",
    "br",
    "strong",
    "em",
    "s",
    "code",
    "pre",
    "a",
    "blockquote",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
}


_COMMENT_ATTRS: Final[dict[str, set[str]]] = {
    "a": {"href", "rel", "target"},
    "*": {"class"},
}


_HEADING_RE = re.compile(r"^(#{2,3})\s+(.+?)\s*$", re.MULTILINE)


_CODE_FENCE_RE = re.compile(r"^```", re.MULTILINE)


_MATH_RE = re.compile(r"\$\$.+?\$\$|\\\[.+?\\\]", re.DOTALL)


_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")


TAG_RE = re.compile(r"<[^>]+>")


_EXTERNAL_LINK_RE = re.compile(r'<a( href="https?://[^"]*")')


@dataclass(frozen=True, slots=True)
class Heading:
    """Пункт оглавления."""

    level: int
    title: str
    anchor: str


@dataclass(frozen=True, slots=True)
class ParsedContent:
    """Результат разбора текста материала."""

    html: str
    headings: list[Heading]
    word_count: int
    reading_time_minutes: int
    code_block_count: int
    math_block_count: int
    image_count: int
    difficulty: int
    plain_text: str
    #: Предложения текста в порядке чтения; их номера проставлены в `html`.
    segments: list[Segment]

    def toc_json(self) -> list[dict[str, Any]]:
        """Оглавление в виде, пригодном для JSONB и фронтенда."""
        return [{"level": h.level, "title": h.title, "anchor": h.anchor} for h in self.headings]


def _extract_headings(markdown: str) -> list[Heading]:
    """Собирает заголовки H2-H3 с устойчивыми якорями."""
    headings: list[Heading] = []
    seen: dict[str, int] = {}
    for match in _HEADING_RE.finditer(markdown):
        title = match.group(2).strip()
        base = slugify(title, max_length=80) or "section"
        count = seen.get(base, 0)
        seen[base] = count + 1
        anchor = base if count == 0 else f"{base}-{count}"
        headings.append(Heading(level=len(match.group(1)), title=title, anchor=anchor))
    return headings


def _estimate_difficulty(word_count: int, code_blocks: int, math_blocks: int) -> int:
    """Грубая оценка сложности 1-5: длина плюс плотность кода и формул."""
    score = 1.0
    score += min(2.0, word_count / 1500)
    score += min(1.0, code_blocks * 0.25)
    score += min(1.0, math_blocks * 0.4)
    return max(_MIN_DIFFICULTY, min(_MAX_DIFFICULTY, round(score)))


def sanitize_article_html(html: str) -> str:
    """Очищает разметку материала по закрытому списку.

    Список закрытый: разрешено перечисленное, вырезано всё остальное. Обратный
    подход — «запрещаем известное плохое» — проигрывает всегда, потому что
    список известного плохого пополняется быстрее, чем код.
    """
    return nh3.clean(
        html,
        tags=_ARTICLE_TAGS,
        attributes={key: set(value) for key, value in _ARTICLE_ATTRS.items()},
        url_schemes=_ARTICLE_SCHEMES,
        link_rel=None,
        strip_comments=False,
    )


def render_article_html(markdown: str) -> str:
    """Разметка материала до расстановки пометок предложений.

    Отдельная функция, а не строка внутри разбора: пометки — служебный проход
    поверх готовой разметки, и должно существовать место, где видно разметку
    без них. Им пользуется проверка того, что проход ничего в ней не меняет.
    """
    return sanitize_article_html(_md.render(markdown))


def parse_markdown(markdown: str, locale: Locale) -> ParsedContent:
    """Превращает Markdown в HTML и вычисляет признаки материала.

    Язык нужен разбору на предложения: точка после «т» заканчивает фразу
    по-английски и не заканчивает по-русски, и списки сокращений у языков
    разные.

    Признаки считаются до разметки предложений, а не после. Пометки — это
    теги, и хотя `TAG_RE` их снимает, считать объём текста по разметке,
    добавленной служебным проходом, значило бы ставить длину статьи в
    зависимость от него.
    """
    html = render_article_html(markdown)
    plain = TAG_RE.sub(" ", html)
    words = [w for w in plain.split() if w.strip()]
    word_count = len(words)
    code_blocks = _CODE_FENCE_RE.findall(markdown).__len__() // 2
    math_blocks = len(_MATH_RE.findall(markdown))
    images = len(_IMAGE_RE.findall(markdown))

    marked = segment_article(html, locale)

    return ParsedContent(
        html=marked.html,
        segments=marked.segments,
        headings=_extract_headings(markdown),
        word_count=word_count,
        reading_time_minutes=max(1, round(word_count / _WORDS_PER_MINUTE)),
        code_block_count=code_blocks,
        math_block_count=math_blocks,
        image_count=images,
        difficulty=_estimate_difficulty(word_count, code_blocks, math_blocks),
        plain_text=" ".join(words),
    )


def render_user_markdown(markdown: str) -> str:
    """Разбирает Markdown из пользовательского ввода без сырого HTML.

    Используется для комментариев: содержимое не доверенное, поэтому теги
    экранируются, а внешние ссылки помечаются `rel`, чтобы не передавать
    вес страницы и не открывать окно с доступом к `window.opener`.
    """
    html = _user_md.render(markdown)
    marked = _EXTERNAL_LINK_RE.sub(
        r'<a\1 rel="nofollow noopener noreferrer" target="_blank"',
        html,
    )
    # Вторая, независимая от парсера линия — уже на сервере. Прежде она была
    # объявлена на клиенте, но DOMPurify без DOM отключается и возвращает вход
    # как есть: в серверной отрисовке, то есть в самом HTML документа, второго
    # рубежа не существовало вовсе.
    return nh3.clean(
        marked,
        tags=_COMMENT_TAGS,
        attributes={key: set(value) for key, value in _COMMENT_ATTRS.items()},
        url_schemes=_ARTICLE_SCHEMES,
        link_rel=None,
    )


def excerpt(text: str, limit: int = 200) -> str:
    """Обрезает текст по границе слова — для описаний и превью."""
    clean = " ".join(TAG_RE.sub(" ", text).split())
    if len(clean) <= limit:
        return clean
    return clean[:limit].rsplit(" ", 1)[0] + "…"
