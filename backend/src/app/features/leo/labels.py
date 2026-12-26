"""Подписи шагов агента: то, что читатель видит в ходе работы.

Строка шага состоит из двух частей, и живут они в разных местах. Название
действия — «Поиск по блогу», «Читаю статью» — рисует виджет по имени
инструмента. Здесь — вторая половина: чем именно этот шаг кончился.

Отсюда правило, которому подчиняются все подписи в инструментах: подпись не
повторяет действие и не называет инструмент. «Поиск по блогу — поиск
«RFM-анализ»: 3» читается как сбой; «Поиск по блогу — «RFM-анализ», 3
материала» читается как фраза.

Служебных двоеточий тоже нет. `блоки: 0`, `вопрос: пусто`, `traceback:
ошибки нет` — это формат журнала, а не язык, которым разговаривают с
человеком; читателю они говорят ровно столько же, сколько имя функции.
"""

from typing import Final

from app.shared.enums import Locale

# Остаток от деления, по которому выбирается форма слова. Правило русского
# счёта: 1 материал, 2 материала, 5 материалов, и особняком — вторая
# десятка, где всё «материалов». В английском форм две: 1 post, 2 posts.
_TEEN: Final = range(11, 15)

RuForms = tuple[str, str, str]
EnForms = tuple[str, str]


def plural(count: int, one: str, few: str, many: str) -> str:
    """Число со словом в нужной форме: «1 материал», «3 материала», «5 материалов»."""
    if count % 100 in _TEEN:
        return f"{count} {many}"
    last = count % 10
    if last == 1:
        return f"{count} {one}"
    if last in {2, 3, 4}:
        return f"{count} {few}"
    return f"{count} {many}"


def counted(count: int, locale: Locale, ru: RuForms, en: EnForms) -> str:
    """Число со словом на языке читателя."""
    if locale == Locale.EN:
        return f"{count} {en[0] if count == 1 else en[1]}"
    return plural(count, *ru)


def posts(count: int, locale: Locale) -> str:
    """Счёт материалов блога."""
    return counted(count, locale, ("материал", "материала", "материалов"), ("post", "posts"))


def exercises(count: int, locale: Locale) -> str:
    """Счёт заданий."""
    return counted(count, locale, ("задание", "задания", "заданий"), ("exercise", "exercises"))


def blocks(count: int, locale: Locale) -> str:
    """Счёт блоков страницы."""
    return counted(count, locale, ("блок", "блока", "блоков"), ("block", "blocks"))


def datasets(count: int, locale: Locale) -> str:
    """Счёт наборов данных."""
    return counted(count, locale, ("набор", "набора", "наборов"), ("dataset", "datasets"))


def tables(count: int, locale: Locale) -> str:
    """Счёт таблиц в схеме."""
    return counted(count, locale, ("таблица", "таблицы", "таблиц"), ("table", "tables"))


def rows(count: int, locale: Locale) -> str:
    """Счёт строк таблицы."""
    return counted(count, locale, ("строка", "строки", "строк"), ("row", "rows"))
