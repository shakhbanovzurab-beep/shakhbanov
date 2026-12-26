"""Деление текста на предложения: границы, сокращения, инициалы и длина кусков."""

import re
from typing import Final

from app.shared.enums import Locale

# Конец предложения: точка, восклицательный, вопросительный, многоточие —
# возможно, несколько подряд («?!»), — затем закрывающие кавычки и скобки,
# затем пробел. Кавычка после точки важна: «…сомневаясь». Дальше начинается
# новое.» без неё резалось бы перед кавычкой.
_BOUNDARY_RE: Final = re.compile(r'([.!?…]+)(["»”’\')\]]*)(\s+)')


# Начало следующего предложения. Строчная буква после точки почти всегда
# значит, что точка была не концом фразы, а частью сокращения или инициала.
_OPENS_SENTENCE_RE: Final = re.compile(r'[«"“\'(\[—–\-]*[A-ZА-ЯЁ0-9]')


# Сокращения, после которых точка не заканчивает предложение. Список закрытый
# и короткий: он ловит то, что реально встречается в текстах блога, а не
# пытается описать язык целиком. Ошибка здесь не ломает ничего, кроме длины
# фразы под подсветкой, поэтому гнаться за полнотой незачем.
_ABBREVIATIONS: Final[dict[Locale, frozenset[str]]] = {
    Locale.RU: frozenset(
        {
            "т",
            "е",
            "д",
            "п",
            "к",
            "г",
            "гг",
            "в",
            "вв",
            "см",
            "ср",
            "стр",
            "с",
            "руб",
            "коп",
            "тыс",
            "млн",
            "млрд",
            "им",
            "ул",
            "кв",
            "обл",
            "др",
            "пр",
            "рис",
            "табл",
            "гл",
            "разд",
            "напр",
            "проф",
            "акад",
            "доц",
            "ред",
            "изд",
            "сокр",
            "мин",
            "сек",
            "ч",
            "мм",
            "км",
        },
    ),
    Locale.EN: frozenset(
        {
            "mr",
            "mrs",
            "ms",
            "dr",
            "prof",
            "inc",
            "ltd",
            "co",
            "corp",
            "vs",
            "etc",
            "eg",
            "ie",
            "fig",
            "no",
            "st",
            "jr",
            "sr",
            "ph",
            "approx",
            "al",
            "ca",
            "cf",
            "dept",
            "est",
            "min",
            "max",
            "sec",
            "vol",
            "ed",
        },
    ),
}


# Одиночная заглавная буква с точкой — инициал: «Г. Лебон», «W. James».
# Резать после неё значит отрывать имя от фамилии.
_INITIAL_RE: Final = re.compile(r"(?:^|\s)[A-ZА-ЯЁ]$")


# Слово перед точкой: по нему проверяется список сокращений.
_LAST_WORD_RE: Final = re.compile(r"([A-Za-zА-Яа-яЁё]+)$")


# Короче этого предложение не живёт отдельной пометкой, а прирастает к
# соседнему. «Да.» под подсветкой мелькает быстрее, чем глаз её находит, а в
# синтезе отдельным запросом звучит оборванно.
_MIN_CHARS: Final = 60


# Длиннее этого фраза режется по внутренней паузе. Предел не про речь, а про
# подсветку: абзац в одно предложение на четыреста знаков подсвечивается
# целиком, и смысла в такой подсветке столько же, сколько в подсветке абзаца.
_MAX_CHARS: Final = 360


# Внутренние паузы для переноса длинной фразы, в порядке предпочтения.
_SOFT_BREAKS: Final = ("; ", " — ", " – ", ": ", ", ")


# Ниже этой доли длины кусок слишком мал, чтобы ради него резать фразу.
_SOFT_BREAK_MARGIN: Final = 0.25


def _splits_here(text: str, end: int, locale: Locale) -> bool:
    """Кончается ли предложение на этой точке.

    Отрицательные признаки проверяются по слову перед точкой: инициал,
    сокращение из списка и число («1894 г.» режется по `г`, а «3.14» — по
    цифре слева).
    """
    head = text[:end]
    if head.endswith("."):
        stem = head[:-1]
        if _INITIAL_RE.search(stem):
            return False
        word = _LAST_WORD_RE.search(stem)
        if word is not None and word.group(1).lower() in _ABBREVIATIONS[locale]:
            return False
        if stem[-1:].isdigit():
            return False
    return True


def _sentence_bounds(text: str, locale: Locale) -> list[int]:
    """Позиции, на которых текст блока делится на предложения."""
    bounds: list[int] = []
    for match in _BOUNDARY_RE.finditer(text):
        # Граница ставится после пробела: пробел принадлежит закончившейся
        # фразе, иначе следующая начиналась бы с него и подсветка съезжала
        # влево на символ.
        cut = match.end()
        if not _splits_here(text, match.end(1), locale):
            continue
        tail = text[cut:]
        if tail and not _OPENS_SENTENCE_RE.match(tail):
            continue
        bounds.append(cut)
    return bounds


def _soft_cut(text: str) -> int | None:
    """Внутренняя пауза ближе к середине слишком длинной фразы."""
    middle = len(text) // 2
    margin = int(len(text) * _SOFT_BREAK_MARGIN)
    for mark in _SOFT_BREAKS:
        best: int | None = None
        start = text.find(mark, margin)
        while start != -1 and start < len(text) - margin:
            if best is None or abs(start - middle) < abs(best - middle):
                best = start
            start = text.find(mark, start + 1)
        if best is not None:
            return best + len(mark)
    return None


def _shaped(pieces: list[tuple[int, int]], text: str) -> list[tuple[int, int]]:
    """Сводит куски к рабочей длине: короткие склеивает, длинные режет."""
    merged: list[tuple[int, int]] = []
    for start, end in pieces:
        if merged and len(text[merged[-1][0] : end].strip()) <= _MIN_CHARS:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))

    shaped: list[tuple[int, int]] = []
    for start, end in merged:
        cut = _soft_cut(text[start:end]) if end - start > _MAX_CHARS else None
        if cut is None:
            shaped.append((start, end))
        else:
            shaped.extend(((start, start + cut), (start + cut, end)))
    return shaped


def _tight(text: str, pieces: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Убирает пробелы с краёв кусков.

    Граница предложения ставится после пробела, и пробел этот достаётся
    закончившейся фразе. В речи он ничего не значит — текст куска всё равно
    нормализуется, — а вот на экране значит: подсветка вытягивалась хвостом за
    точку, до первой буквы следующей фразы.

    Пробел между фразами после обрезки не принадлежит никакому куску и
    остаётся в разметке непомеченным. Это верно и по смыслу: он разделяет
    предложения, а не входит ни в одно из них.
    """
    tight: list[tuple[int, int]] = []
    for start, end in pieces:
        head, tail = start, end
        while head < tail and text[head].isspace():
            head += 1
        while tail > head and text[tail - 1].isspace():
            tail -= 1
        if head < tail:
            tight.append((head, tail))
    return tight


def sentence_pieces(text: str, locale: Locale) -> list[tuple[int, int]]:
    """Границы кусков блока в порядке чтения."""
    bounds = [0, *_sentence_bounds(text, locale), len(text)]
    raw = [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]
    filled = [piece for piece in raw if text[piece[0] : piece[1]].strip()]
    return _tight(text, _shaped(filled, text))
