"""Разбор HTML статьи на произносимые отрезки и места их знаков в исходной разметке."""

from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from typing import Final

# Блоки, текст которых читается вслух. Таблиц здесь нет намеренно: прочитанная
# подряд таблица — поток чисел без заголовков колонок, по которому слушатель
# не восстановит ни строки. Её место в тексте отмечено, но не озвучено.
HEADING_TAGS: Final[frozenset[str]] = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


SPEAKABLE: Final[frozenset[str]] = HEADING_TAGS | frozenset(
    {"p", "li", "figcaption", "dd", "dt", "summary"},
)


# Куда разбор не заходит вовсе. `pre` — блок кода: читать вслух отступы и
# скобки бессмысленно. `table` — см. выше. Якорь виджета пуст, но внутрь
# него всё равно заглядывать незачем.
_OPAQUE_TAGS: Final[frozenset[str]] = frozenset({"pre", "table", "script", "style", "svg"})


# Формулы markdown-it оставляет неразобранными — `<span class="math inline">`
# и `<div class="math block">`, — а разметку из них собирает KaTeX на
# фронтенде. Внутри лежит исходный TeX: произнесённый вслух, он звучит как
# «\frac 1 2», то есть как мусор. Формула из речи выпадает, текст вокруг неё
# остаётся целым.
_OPAQUE_CLASSES: Final[frozenset[str]] = frozenset({"math", "art-widget"})


# Теги без закрывающей пары. Разбор держит стек открытых элементов, и без
# этого списка первый же `<br>` в тексте оставлял бы в нём мусор, а всё
# последующее считалось бы вложенным в него.
#: Чем кончается ссылка на символ. HTML разрешает обходиться без неё, поэтому
#: длину такой ссылки в разметке приходится смотреть, а не вычислять.
_ENTITY_END: Final = ";"


_VOID_TAGS: Final[frozenset[str]] = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    },
)


@dataclass(slots=True)
class Run:
    """Кусок текста: где он лежит в исходной строке и что означает.

    Длина в разметке и длина в тексте совпадают не всегда: `&amp;` — это пять
    знаков исходника и один знак текста. Поэтому хранится и то и другое.
    """

    start: int
    end: int
    text: str

    @property
    def is_plain(self) -> bool:
        """Отображается ли текст в разметку знак в знак."""
        return len(self.text) == self.end - self.start


@dataclass(slots=True)
class Block:
    """Блок с речью: его тег и текстовые куски внутри него."""

    tag: str
    runs: list[Run] = field(default_factory=list)

    @property
    def start(self) -> int:
        """Где в разметке начинается текст блока."""
        return self.runs[0].start if self.runs else 0


@dataclass(slots=True)
class _Frame:
    """Открытый элемент: его тег, непрозрачность и заведённый им блок."""

    tag: str
    opaque: bool
    block: Block | None


def _opaque_attrs(attrs: list[tuple[str, str | None]]) -> bool:
    """Непрозрачен ли элемент по своим классам."""
    for name, value in attrs:
        if name == "class" and value:
            return any(item in _OPAQUE_CLASSES for item in value.split())
    return False


class Scanner(HTMLParser):
    """Проходит разметку и запоминает, какой текст где лежит.

    `convert_charrefs=False` обязателен. С преобразованием ссылок на символы
    разбор склеивает соседние куски текста и отдаёт их уже раскодированными —
    и тогда длина полученного не равна длине исходной, а смещения, ради
    которых всё и затевалось, перестают на что-либо указывать.
    """

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=False)
        self._source = source
        # Начала строк: позиция разбора приходит парой «строка, отступ», а
        # резать надо строку целиком.
        self._line_at: list[int] = [0]
        for line in source.splitlines(keepends=True):
            self._line_at.append(self._line_at[-1] + len(line))
        self._frames: list[_Frame] = []
        self._blocks: list[Block] = []
        self._open_blocks: list[Block] = []
        self._opaque = 0
        #: Разбор разошёлся с исходником. Размечать такую строку нельзя.
        self.broken = False

    @property
    def blocks(self) -> list[Block]:
        """Блоки с речью в порядке появления текста в разметке."""
        return sorted((block for block in self._blocks if block.runs), key=lambda item: item.start)

    def _offset(self) -> int:
        """Абсолютная позиция разбираемого сейчас куска."""
        line, column = self.getpos()
        return self._line_at[line - 1] + column

    def _record(self, text: str, raw: str) -> None:
        """Запоминает текстовый кусок, если он попадает в речь."""
        start = self._offset()
        if self._source[start : start + len(raw)] != raw:
            # Разбор прочитал не то, что лежит в строке. Такого быть не должно,
            # но если случилось — молчать нельзя: смещения сдвинуты, и вставка
            # пометок изуродует разметку. Материал остаётся без пометок.
            self.broken = True
            return
        if self._opaque or not self._open_blocks:
            return
        self._open_blocks[-1].runs.append(Run(start, start + len(raw), text))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Открывает элемент и, если он говорящий, заводит под него блок."""
        if tag in _VOID_TAGS:
            return
        opaque = tag in _OPAQUE_TAGS or _opaque_attrs(attrs)
        block: Block | None = None
        if not opaque and self._opaque == 0 and tag in SPEAKABLE:
            block = Block(tag=tag)
            self._blocks.append(block)
            self._open_blocks.append(block)
        if opaque:
            self._opaque += 1
        self._frames.append(_Frame(tag=tag, opaque=opaque, block=block))

    def handle_endtag(self, tag: str) -> None:
        """Закрывает элемент вместе со всем, что осталось открытым внутри него."""
        if tag in _VOID_TAGS:
            return
        for position in range(len(self._frames) - 1, -1, -1):
            if self._frames[position].tag != tag:
                continue
            for frame in reversed(self._frames[position:]):
                if frame.opaque:
                    self._opaque -= 1
                if frame.block is not None:
                    self._open_blocks.pop()
            del self._frames[position:]
            return

    def handle_data(self, data: str) -> None:
        """Обычный текст между тегами."""
        self._record(data, data)

    def handle_entityref(self, name: str) -> None:
        """Именованная ссылка на символ: `&amp;`, `&lt;`."""
        raw = self._entity(f"&{name}")
        self._record(unescape(raw), raw)

    def handle_charref(self, name: str) -> None:
        """Числовая ссылка на символ: `&#960;`."""
        raw = self._entity(f"&#{name}")
        self._record(unescape(raw), raw)

    def _entity(self, prefix: str) -> str:
        """Исходный вид ссылки на символ вместе с точкой с запятой, если она есть."""
        start = self._offset() + len(prefix)
        tail = self._source[start : start + 1]
        return prefix + (tail if tail == _ENTITY_END else "")
