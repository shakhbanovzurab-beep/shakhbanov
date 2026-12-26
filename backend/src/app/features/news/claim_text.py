"""Сверка утверждений: текст в сравнимом виде и числа с единицами на двух языках."""

import re
import unicodedata
from typing import Final

#: Множители, которыми пишут большие числа. Нужны, чтобы «1,2 триллиона» и
#: «1.2 trillion» встретились как одно значение, а не разошлись из-за языка.
_SCALES: Final[dict[str, float]] = {
    "тысяч": 1e3, "тыс": 1e3, "thousand": 1e3, "k": 1e3,
    "миллион": 1e6, "млн": 1e6, "million": 1e6, "m": 1e6,
    "миллиард": 1e9, "млрд": 1e9, "billion": 1e9, "b": 1e9, "bn": 1e9,
    "триллион": 1e12, "трлн": 1e12, "trillion": 1e12, "t": 1e12,
}
#: Число в тексте: с разделителями разрядов и дробной частью в любом виде.
#: Число вместе с разделителями. Пробел внутри числа допускается **только**
#: между группами ровно по три цифры: так и выглядит разделитель разрядов.
#: Прежнее выражение разрешало пробел между любыми цифрами и склеивало соседей:
#: в «RTX 5090 32 GB» оно видело одно число 509032, и объём видеопамяти не
#: подтверждался — при том, что в источнике он стоял теми же знаками.
_NUMBER_RE: Final = re.compile(r"\d{1,3}(?:[\s\u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*")

#: Знаки препинания и кавычки всех видов: при сверке цитаты они не значат
#: ничего, а различаются в каждом издании.
_PUNCT_RE: Final = re.compile(r"[^\w\s]", re.UNICODE)

#: Единицы измерения на двух языках. Нужны потому, что статья пишется
#: по-русски, а источник почти всегда английский: «5 долларов за миллион
#: входных токенов» и «$5 per million input tokens» — одно утверждение, и без
#: этой таблицы оно не подтверждалось ни разу.
_UNITS: Final[dict[str, frozenset[str]]] = {
    "token": frozenset({"token", "tokens", "токен", "токена", "токенов"}),
    "dollar": frozenset({"dollar", "dollars", "usd", "доллар", "доллара", "долларов"}),
    "percent": frozenset({"percent", "percentage", "процент", "процента", "процентов"}),
    "parameter": frozenset({"parameter", "parameters", "параметр", "параметра", "параметров"}),
    "word": frozenset({"word", "words", "слово", "слова", "слов"}),
    "watt": frozenset({"watt", "watts", "megawatt", "ватт", "мегаватт"}),
    "user": frozenset({"user", "users", "пользователь", "пользователей"}),
    "month": frozenset({"month", "months", "месяц", "месяца", "месяцев"}),
    "year": frozenset({"year", "years", "год", "года", "лет"}),
}


#: Число с разделителем разрядов-запятой: «5,000», «1,234,567.8». Первая
#: группа без ведущего нуля — «0,125» остаётся дробью.
_GROUPED_RE: Final = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")

#: Кириллица в тексте: по ней источник считается русским, и запятая в нём
#: дробная.
_CYRILLIC_RE: Final = re.compile(r"[а-яё]", re.IGNORECASE)

#: Длина короткого множителя («k», «m», «bn»): он совпадает только целым словом.
_SHORT_SCALE: Final = 2

#: Сколько точек допустимо в числе: одна, дробная. Всё сверх — разделители
#: разрядов, и они склеиваются обратно.
_ONE_DOT: Final = 2

#: Относительная погрешность сравнения чисел. Не «допуск», а защита от
#: двоичного представления: 0.1 + 0.2 != 0.3.
_EPSILON: Final = 1e-9


#: Знаки, которые сами по себе единица измерения. Снимать их вместе с
#: пунктуацией нельзя: «$5» — это пять долларов, и без раскрытия символа
#: единица пропадает, а с ней и подтверждение цены. На живом прогоне так
#: провалились обе строки про стоимость.
_SYMBOLS: Final[dict[str, str]] = {
    "$": " dollar ",
    "€": " euro ",
    "£": " pound ",
    "¥": " yen ",
    "₽": " ruble ",
    "%": " percent ",
}


def _plain(text: str) -> str:
    """Снимает знаки препинания, но не разделитель дробной части.

    Точка между цифрами — часть числа, а не пунктуация. Без этой оговорки
    «82.1» превращалось в «82 1», и результат на бенчмарке не подтверждался
    ни разу: в источнике он есть, а искали мы другое число.

    **Единица, приписанная к числу вплотную, отделяется от него.** «32GB»
    одним словом — это не число и не единица, а третье, чего нет ни в одном
    разборе: поиск числа 32 в «32gb» не находит ничего. Спецификации пишут
    именно так, и на живом прогоне из-за этого не подтвердились все пять
    объёмов видеопамяти подряд — при том, что в источнике они стояли теми же
    знаками. Тот же случай, что и со знаком валюты, только с другой стороны
    числа.
    """
    kept: list[str] = []
    last = len(text) - 1
    for index, char in enumerate(text):
        if char.isalpha() and index > 0 and text[index - 1].isdigit():
            kept.append(" ")
            kept.append(char)
        elif char.isalnum() or char.isspace():
            kept.append(char)
        elif (
            char in ".,"
            and 0 < index < last
            and text[index - 1].isdigit()
            and text[index + 1].isdigit()
        ):
            # Знак сохраняется как есть: «5,000» в английском источнике —
            # пять тысяч, и превращённое в «5.000» оно читалось как пять.
            kept.append(char)
        else:
            kept.append(" ")
    return "".join(kept)


def normalize(text: str) -> str:
    """Текст в виде, пригодном для сравнения.

    Регистр, знаки препинания и виды пробелов снимаются: кавычки-ёлочки у
    одного издания и прямые у другого — не разница в содержании. Знаки валют
    и процента, наоборот, раскрываются в слова: они несут смысл.
    """
    folded = unicodedata.normalize("NFKC", text).casefold()
    for symbol, word in _SYMBOLS.items():
        folded = folded.replace(symbol, word)
    return " ".join(_plain(folded).split())


def amount(raw: str, *, grouped_commas: bool = False) -> float | None:
    """Число из строки вместе с множителем, если он назван словом.

    `grouped_commas` — текст английский, и запятая между группами по три
    цифры разделяет разряды: «5,000A» — пять тысяч ампер. В русском тексте
    запятая дробная, и «1,125» — это чуть больше единицы, а не тысяча.
    """
    found = _NUMBER_RE.search(raw)
    if found is None:
        return None
    digits = found.group().replace(" ", "").replace(" ", "")
    if grouped_commas and _GROUPED_RE.fullmatch(digits):
        digits = digits.replace(",", "")
    # Запятая как дробный разделитель встречается в русском тексте, точка —
    # в английском; разделителем разрядов бывает и то и другое.
    cleaned = digits.replace(",", ".") if digits.count(",") == 1 else digits.replace(",", "")
    parts = cleaned.split(".")
    if len(parts) > _ONE_DOT:
        cleaned = "".join(parts[:-1]) + "." + parts[-1]
    try:
        value = float(cleaned)
    except ValueError:
        return None

    tail = normalize(raw[found.end():]).split(maxsplit=1)
    first = tail[0] if tail else ""
    for word, scale in _SCALES.items():
        # Слово целиком, а у длинных — с окончанием («миллиона»). Буква «k»
        # в начале «kW» тысячей не делает: «250 kW» читалось как 250 000, и
        # мощность стойки из источника не подтверждалась.
        if first == word or (len(word) > _SHORT_SCALE and first.startswith(word)):
            return value * scale
    return value


def _same(left: float, right: float) -> bool:
    """Одно ли это число. Допуска нет — только защита от двоичной дроби."""
    return abs(left - right) <= _EPSILON * max(abs(left), abs(right), 1.0)


def number_in(value: float, haystack: str) -> bool:
    """Встречается ли это значение в тексте источника."""
    for found in _NUMBER_RE.finditer(haystack):
        candidate = amount(
            haystack[found.start() : found.end() + 20],
            grouped_commas=_CYRILLIC_RE.search(haystack) is None,
        )
        if candidate is not None and _same(candidate, value):
            return True
    return False


def numbers_of(text: str) -> set[float]:
    """Все числа текста в сравнимом виде — тем же разбором, что и сверка.

    Языковые версии сравнивались своим разбором, и он расходился с этим:
    «37,900» в английской версии читалось как 37,9, а «37 900» в русской —
    как 37 900 и ещё отдельно 900. Версии с одними и теми же фактами
    «расходились»; замер 13 октября — 12 черновиков за сутки.
    """
    plain = normalize(text)
    grouped = _CYRILLIC_RE.search(plain) is None
    found: set[float] = set()
    for number in _NUMBER_RE.finditer(plain):
        value = amount(plain[number.start() : number.end() + 20], grouped_commas=grouped)
        if value is not None:
            found.add(value)
    return found


def same_numbers(smaller: set[float], larger: set[float]) -> bool:
    """Есть ли каждое число первого набора во втором."""
    return all(any(_same(left, right) for right in larger) for left in smaller)


def unit_holds(raw: str, haystack: str) -> bool:
    """Есть ли в источнике та же единица измерения, пусть и на другом языке.

    Ищется известная единица из таблицы: у неё есть написания на обоих языках,
    и достаточно, чтобы хоть одно нашлось в источнике.

    Если известной единицы в утверждении нет, требование снимается, и число
    сверяется по значению. Выдумывать единицу из последнего слова фразы
    нельзя: цифра бывает частью названия — «Claude Opus 5», «GPT-6», «o5», — и
    тогда «единицей» становилось случайное слово, а верное утверждение
    оказывалось неподтверждённым. Так провалилось «по умолчанию у Claude Opus
    5 нет доступа к интернету».
    """
    said = normalize(raw)
    for spellings in _UNITS.values():
        if any(word in said for word in spellings):
            return any(word in haystack for word in spellings)
    return True
