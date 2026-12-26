"""Человекопонятные адреса: транслитерация заголовка в стабильный слаг.

Русский и английский заголовки приводятся к адресу по-разному, потому что
по-разному устроены поисковики, для которых этот адрес пишется.

Яндекс разбирает кириллицу в адресе как слово и показывает его в выдаче,
поэтому русский заголовок транслитерируется по таблице самого Яндекса:
`ы` и `й` дают `y`, `х` — `h`, `ц` — `c`, `щ` — `sch`. Это не ISO 9 и не
BGN/PCGN: `unidecode` из `python-slugify` дал бы «gradientnyi spusk», а
поиск в Яндексе ждёт «gradientnyy-spusk».

Google читает английский адрес как обычный текст и ценит короткие
осмысленные слова, поэтому английский заголовок в транслитерации не
нуждается — только в нормализации и отбрасывании служебных слов.
"""

import re
import unicodedata

from app.shared.enums import Locale

# Таблица Яндекса. Мягкий и твёрдый знак не дают букв: «статья» → «statya»,
# а не «stat-ya» — лишний дефис резал бы слово надвое.
_RU_TABLE: dict[str, str] = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}

# Служебные слова: предлоги, союзы и частицы, за которыми не ходят в поиск.
# Вопросительные слова («как», «почему», «what», «how») сюда не входят
# намеренно — это запрос читателя, и в адресе он нужен.
_RU_STOPWORDS = frozenset({
    "в", "во", "на", "с", "со", "к", "ко", "о", "об", "от", "до", "из", "за",
    "по", "при", "для", "над", "под", "у", "и", "а", "но", "же", "ли", "бы",
})
_EN_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for",
    "with", "is", "are", "was", "were", "be", "by", "from",
})

# Ниже двух слов чистка отменяется: адрес из одного предлога не читается.
_MIN_WORDS_AFTER_CLEANUP = 2

# Длина адреса. Больше семидесяти знаков поисковики обрезают в выдаче, и
# хвост слага перестаёт что-либо сообщать читателю.
SLUG_MAX_LENGTH = 70
_FALLBACK_SLUG = "post"

# Слова режутся по границам букв и цифр любого алфавита: разбивать текст
# нужно до транслитерации, иначе кириллические служебные слова сравнивались
# бы с уже латинскими и ни одно из них не нашлось бы.
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_NON_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _transliterate(text: str) -> str:
    """Кириллицу — по таблице Яндекса, остальное — как есть."""
    return "".join(_RU_TABLE.get(char, char) for char in text)


def _fold_to_ascii(text: str) -> str:
    """Снимает диакритику: «Über» → «uber», «naïve» → «naive»."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _drop_stopwords(words: list[str], stopwords: frozenset[str]) -> list[str]:
    """Убирает служебные слова, пока в адресе остаётся смысл.

    Заголовок целиком из предлогов теоретически возможен («Из-за и для»),
    и вычистить его до пустой строки нельзя: адрес обязан существовать.
    Поэтому чистка отменяется, если после неё осталось меньше двух слов.
    """
    kept = [word for word in words if word not in stopwords]
    return kept if len(kept) >= _MIN_WORDS_AFTER_CLEANUP else words


def _truncate(words: list[str], limit: int) -> list[str]:
    """Режет адрес по границе слова, а не по символу.

    Обрубок вроде «gradientnyy-spu» читателю ничего не говорит и в выдаче
    выглядит как опечатка, поэтому последнее слово либо влезает целиком,
    либо не попадает вовсе. Единственное исключение — первое слово: если
    оно само длиннее лимита, резать приходится по букве.
    """
    result: list[str] = []
    length = 0
    for word in words:
        extra = len(word) + (1 if result else 0)
        if length + extra > limit:
            break
        result.append(word)
        length += extra
    return result or [words[0][:limit]]


def slugify_title(title: str, locale: Locale = Locale.RU, *, limit: int = SLUG_MAX_LENGTH) -> str:
    """Строит адрес из заголовка на языке этого заголовка.

    Порядок шагов важен: сначала заголовок делится на слова и чистится от
    служебных, и только потом слова латинизируются. Обратный порядок оставил
    бы в адресе все предлоги — искать «v» среди уже транслитерированных слов
    бессмысленно.
    """
    # Апостроф внутри слова склеивает, а не разрывает: «don't» → «dont».
    text = title.lower().replace("'", "").replace("’", "")
    words = _WORD_RE.findall(text)
    if not words:
        return _FALLBACK_SLUG

    stopwords = _RU_STOPWORDS if locale == Locale.RU else _EN_STOPWORDS
    words = _drop_stopwords(words, stopwords)

    latin: list[str] = []
    for word in words:
        converted = _transliterate(word) if locale == Locale.RU else word
        cleaned = _NON_SLUG_RE.sub("", _fold_to_ascii(converted))
        if cleaned:
            latin.append(cleaned)
    if not latin:
        return _FALLBACK_SLUG

    return "-".join(_truncate(latin, limit))


def numbered_slug(base: str, suffix: int, *, limit: int = SLUG_MAX_LENGTH) -> str:
    """Вариант адреса с порядковым номером — для разрешения совпадений.

    Номер обязан уместиться в лимит, поэтому место под него освобождается
    из основы, а не приписывается сверх неё.
    """
    tail = f"-{suffix}"
    return f"{base[: limit - len(tail)].rstrip('-')}{tail}"
