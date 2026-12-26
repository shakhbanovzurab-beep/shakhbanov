"""Нормализация присланного читателем текста и честный подсчёт длины.

Ограничение «не длиннее N символов» обходится тривиально, если мерить
исходную строку. Совместимые формы Unicode раскрываются при нормализации
(`ﬁ` — один знак, `fi` — два), невидимые управляющие символы занимают место,
но ничего не показывают, а комбинирующие метки позволяют нарисовать одну
букву сотней кодовых точек.

Поэтому текст сначала приводится к канону, и лимит проверяется по видимым
знакам уже нормализованной строки. В базу попадает ровно то, что было
проверено: иначе проверяли бы одно, а показывали другое.
"""

import re
import unicodedata
from typing import Final

# NFKC, а не NFC: он схлопывает совместимые формы, которыми обходят и лимит
# длины, и текстовые фильтры — лигатуры, ｐｏｌｎｏｓｈｉｒｉｎｎｙｅ знаки, ⅓, ﷽.
_NORMAL_FORM: Final = "NFKC"

# Управляющие символы, которым место в тексте комментария.
_ALLOWED_CONTROLS: Final = frozenset("\n\t")

# Категории, которые вырезаются целиком:
#   Cf — невидимые форматирующие: нулевой ширины, мягкий перенос и метки
#        направления письма, которыми текст переворачивают задом наперёд;
#   Cc — прочие управляющие;
#   Cs — одиночные суррогаты, валидным текстом быть не могут;
#   Co — частная область: у читателя на её месте пустой квадрат.
_STRIPPED_CATEGORIES: Final = frozenset({"Cf", "Cc", "Cs", "Co"})

# Комбинирующие метки. Ими рисуют «зал̷̢͈г̸̰о̶» — букву с хвостом из сотни
# диакритик: видимой длины он не добавляет, а место в лимите занимает. Две
# метки на знак покрывают любой живой язык, включая вьетнамский и иврит.
_MARK_CATEGORIES: Final = frozenset({"Mn", "Me", "Mc"})
MAX_MARKS_PER_CHARACTER: Final = 2

_BLANK_LINES_RE: Final = re.compile(r"\n{3,}")
_INLINE_SPACES_RE: Final = re.compile(r"[^\S\n]{2,}")
_TRAILING_SPACES_RE: Final = re.compile(r"[^\S\n]+\n")


def _drop_invisible(text: str) -> str:
    """Убирает невидимые и управляющие символы, кроме перевода строки и табуляции."""
    return "".join(
        char
        for char in text
        if char in _ALLOWED_CONTROLS or unicodedata.category(char) not in _STRIPPED_CATEGORIES
    )


def _cap_combining_marks(text: str) -> str:
    """Оставляет не больше двух комбинирующих меток подряд."""
    kept: list[str] = []
    run = 0
    for char in text:
        if unicodedata.category(char) in _MARK_CATEGORIES:
            run += 1
            if run > MAX_MARKS_PER_CHARACTER:
                continue
        else:
            run = 0
        kept.append(char)
    return "".join(kept)


def normalize_user_text(raw: str) -> str:
    """Приводит присланный текст к виду, пригодному для проверки и хранения.

    Порядок шагов важен: нормализация раскрывает совместимые формы и может
    склеить букву с меткой в один знак, поэтому и вырезание невидимого, и
    ограничение меток идут после неё, а не до.
    """
    unified = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _cap_combining_marks(_drop_invisible(unicodedata.normalize(_NORMAL_FORM, unified)))
    text = _TRAILING_SPACES_RE.sub("\n", _INLINE_SPACES_RE.sub(" ", text))
    return _BLANK_LINES_RE.sub("\n\n", text).strip()


def visible_length(text: str) -> int:
    """Длина в видимых знаках: комбинирующая метка своего места не занимает."""
    return sum(1 for char in text if unicodedata.category(char) not in _MARK_CATEGORIES)
