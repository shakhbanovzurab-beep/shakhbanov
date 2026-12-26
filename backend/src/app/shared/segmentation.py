"""Разрезание текста материала на предложения с устойчивыми номерами.

Это структурный указатель текста — того же рода, что оглавление, — а не часть
озвучки. Озвучка его первый потребитель, но не единственный: по номеру
предложения читатель перепрыгивает в аудио, возвращается к месту, где бросил
чтение, и переходит на абзац вперёд и назад. Поэтому разбор живёт рядом с
разбором Markdown и считается один раз при публикации.

Считать его дважды — на бэкенде для синтеза и на фронтенде для подсветки —
нельзя в принципе. Две реализации правил переноса предложения на двух языках
разойдутся на первой же аббревиатуре, и тогда подсветка встанет не на ту
фразу, а щелчок по абзацу перемотает не туда. Номер должен быть один, и
выдаёт его тот, кто режет текст: HTML уезжает к читателю уже с пометками
`data-s`, а к синтезатору уходит ровно тот текст, который под ними лежит.

Предложение не совпадает с элементом разметки: «Он писал <em>много</em> и
быстро.» — одно предложение и три текстовых узла. Поэтому пометка ставится не
одним элементом на предложение, а одним на каждый кусок текста; номер у всех
кусков общий. Фронтенд ищет `[data-s="12"]` и получает столько элементов,
сколько их пришлось на фразу, — это и подсвечивается, и щёлкается одинаково.

**Разметка не пересобирается.** Вывод отличается от ввода ровно вставленными
`<span>` и больше ничем: разбор ищет смещения в исходной строке, а результат
склеивается из её же кусков. Это не аккуратность ради аккуратности. Первая
версия строила дерево и печатала его заново — и печатала по-своему: порядок
атрибутов менялся, кавычки становились одинарными, `&quot;` разворачивались в
настоящие. Якорь виджета `<div class="art-widget" data-widget=… data-props=…>`
после такой печати переставал совпадать с выражением, которым его ищет
фронтенд, и весь интерактив статьи молча исчезал. Разбор текста не вправе
менять разметку, которую он разбирает.
"""

from dataclasses import dataclass

from bs4 import BeautifulSoup

from app.shared.enums import Locale
from app.shared.html_scan import HEADING_TAGS, SPEAKABLE, Block, Run, Scanner
from app.shared.sentences import sentence_pieces


@dataclass(frozen=True, slots=True)
class Segment:
    """Кусок текста под своим номером: то, что синтезируется и подсвечивается."""

    index: int
    text: str
    #: Тег блока, из которого кусок взят: `p`, `h2`, `li`.
    block: str = "p"
    #: Последняя фраза своего блока.
    closes_block: bool = False

    @property
    def is_heading(self) -> bool:
        """Кусок — заголовок раздела, а не проза."""
        return self.block in HEADING_TAGS


@dataclass(frozen=True, slots=True)
class SegmentedContent:
    """Размеченный HTML и извлечённые из него куски в порядке чтения."""

    html: str
    segments: list[Segment]


def _source_position(run: Run, logical: int, origin: int) -> int:
    """Позиция в разметке для позиции в тексте блока.

    У обычного текста отображение прямое. У ссылки на символ длины не
    совпадают, и граница предложения внутрь неё попадать не должна — она
    прижимается к ближайшему краю: `&nbsp;` целиком принадлежит одной фразе.
    """
    if run.is_plain:
        return run.start + (logical - origin)
    return run.start if logical <= origin else run.end


def _part(index: int, total: int) -> str:
    """Место куска внутри фразы: начало, середина или конец.

    Нужно только оформлению. Фраза с выделением внутри разложена на несколько
    пометок, и скруглять полагается лишь внешние углы: скруглённые на каждой
    пометке дают на стыках защемления, а не мягкие края.
    """
    if index == 0:
        return "open"
    if index == total - 1:
        return "close"
    return "mid"


def _plan(block: Block, pieces: list[tuple[int, int]], first: int) -> list[tuple[int, int, str]]:
    """Куда вставить пометки: позиция, порядок при совпадении, сама вставка."""
    # Сначала — куски каждой фразы по порядку. Их бывает несколько, когда
    # внутри фразы стоит выделение или ссылка: текст тогда разложен на
    # несколько узлов, и пометка приходится на каждый.
    spread: dict[int, list[tuple[int, int]]] = {}
    origin = 0
    for run in block.runs:
        low, high = origin, origin + len(run.text)
        origin = high
        for shift, (start, end) in enumerate(pieces):
            head, tail = max(start, low), min(end, high)
            if head >= tail:
                continue
            spread.setdefault(shift, []).append(
                (_source_position(run, head, low), _source_position(run, tail, low)),
            )

    inserts: list[tuple[int, int, str]] = []
    for shift, parts in spread.items():
        for index, (opens, closes) in enumerate(parts):
            # У цельной фразы место не помечается вовсе: она и начало, и
            # конец, и лишний атрибут на каждой фразе статьи — это килобайты
            # разметки ради того, что выводится из его отсутствия.
            where = f' data-s-part="{_part(index, len(parts))}"' if len(parts) > 1 else ""
            # Закрывающая пометка идёт первой в своей позиции: фразы стыкуются
            # вплотную, и открытая раньше закрытой дала бы вложенность.
            inserts.append((opens, 1, f'<span data-s="{first + shift}"{where}>'))
            inserts.append((closes, 0, "</span>"))
    return inserts


def _spliced(html: str, inserts: list[tuple[int, int, str]]) -> str:
    """Собирает размеченную строку из кусков исходной и вставок между ними."""
    if not inserts:
        return html
    inserts.sort(key=lambda item: (item[0], item[1]))
    parts: list[str] = []
    cursor = 0
    for position, _, text in inserts:
        parts.append(html[cursor:position])
        parts.append(text)
        cursor = position
    parts.append(html[cursor:])
    return "".join(parts)


def segment_article(html: str, locale: Locale) -> SegmentedContent:
    """Размечает текст материала номерами предложений.

    Номера сквозные по документу и идут подряд в порядке чтения: по ним
    строится и лента временных меток озвучки, и переход «предыдущий кусок —
    следующий», которому иначе пришлось бы каждый раз обходить документ.

    Разметка при этом остаётся прежней до байта, кроме вставленных пометок.
    Если разбор хоть в одном месте разошёлся с исходной строкой, материал
    возвращается вовсе без пометок: озвучка от этого не появится, а вот
    испорченная разметка испортила бы саму статью.
    """
    scanner = Scanner(html)
    scanner.feed(html)
    scanner.close()
    if scanner.broken:
        return SegmentedContent(html=html, segments=[])

    segments: list[Segment] = []
    inserts: list[tuple[int, int, str]] = []
    for block in scanner.blocks:
        text = "".join(run.text for run in block.runs)
        if not text.strip():
            continue
        pieces = sentence_pieces(text, locale)
        if not pieces:
            continue
        # Номер первого куска запоминается до записи: `segments` растёт по
        # ходу, и вычисление его длины внутри выражения дало бы каждому
        # следующему куску номер, сдвинутый на уже добавленные.
        first = len(segments)
        inserts.extend(_plan(block, pieces, first))
        segments.extend(
            Segment(
                index=first + shift,
                text=" ".join(text[start:end].split()),
                block=block.tag,
                closes_block=shift == len(pieces) - 1,
            )
            for shift, (start, end) in enumerate(pieces)
        )

    return SegmentedContent(html=_spliced(html, inserts), segments=segments)


def segments_of(html: str) -> list[Segment]:
    """Куски уже размеченного текста — без повторного разбора предложений.

    Размеченный HTML хранится в базе, и заново решать, где кончается фраза,
    незачем: границы в нём уже проставлены. Озвучка читает именно их, поэтому
    текст под номером и текст в запросе к синтезатору совпадают дословно.

    Язык здесь и не нужен — и это признак того, что разбор сделан один раз.
    Правила переноса предложения применены при публикации; всё, что читает
    текст после неё, читает готовые границы, а не расставляет свои.
    """
    soup = BeautifulSoup(html, "html.parser")
    collected: dict[int, list[str]] = {}
    blocks: dict[int, str] = {}
    # Последний номер в каждом блоке: по нему видно, где кончается абзац, а
    # значит где в озвучке стоит пауза длиннее обычной.
    closing: dict[int, int] = {}

    for span in soup.find_all("span", attrs={"data-s": True}):
        raw = span.get("data-s")
        if not isinstance(raw, str) or not raw.isdigit():
            continue
        index = int(raw)
        collected.setdefault(index, []).append(span.get_text())
        owner = span.find_parent(list(SPEAKABLE))
        tag = owner.name if owner is not None else "p"
        blocks[index] = tag
        key = id(owner) if owner is not None else index
        closing[key] = max(closing.get(key, index), index)

    ends = set(closing.values())
    return [
        Segment(
            index=index,
            text=" ".join("".join(parts).split()),
            block=blocks.get(index, "p"),
            closes_block=index in ends,
        )
        for index, parts in sorted(collected.items())
    ]
