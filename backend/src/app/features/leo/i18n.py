"""Тексты Leo на языке читателя.

У сайта две языковые версии, и это два разных сайта для двух читателей, а не
один с переводом. Всё, что Leo говорит сам, — описания инструментов, которые
читает модель, подписи шагов, отказы, сводки и сообщения об ошибках, —
существует в обеих версиях, и выбирает между ними язык обращения, а не
случай.

Фраза хранит обе версии рядом. Так забыть одну из них нельзя: строка без
английской версии не соберётся, а не уедет английскому читателю по-русски.
Описания инструментов собираются той же функцией, что и ответы, — модель,
которой описали инструмент по-русски, по-русски и отвечает.
"""

from dataclasses import dataclass
from typing import Any

from app.shared.enums import Locale


@dataclass(frozen=True, slots=True)
class Phrase:
    """Одна фраза в двух языковых версиях.

    Подстановки — по именам, через `str.format`: позиционные легко
    перепутать местами, когда в двух языках разный порядок слов.
    """

    ru: str
    en: str

    def __call__(self, locale: Locale, /, **values: object) -> str:
        """Фраза на языке читателя с подставленными значениями."""
        template = self.en if locale == Locale.EN else self.ru
        return template.format(**values) if values else template


# Заголовок или запрос в кавычках того языка, на котором идёт речь: «ёлочки»
# у русского, прямые двойные у английского.
QUOTED = Phrase("«{text}»", '"{text}"')


def localized(value: Any, locale: Locale) -> Any:
    """Разворачивает фразы внутри схемы инструмента.

    Схема параметров — вложенные словари и списки; описания полей в ней
    хранятся фразами, а модели уходят строками на языке обращения.
    """
    if isinstance(value, Phrase):
        return value(locale)
    if isinstance(value, dict):
        return {key: localized(item, locale) for key, item in value.items()}
    if isinstance(value, list):
        return [localized(item, locale) for item in value]
    return value
