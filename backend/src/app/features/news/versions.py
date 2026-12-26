"""Сверка языковых версий заметки между собой — по числам.

Версии пишутся раздельно, из одного пакета фактов (EN-03): общее у них —
факты, а не формулировки, и совпадение чисел проверяется детерминированно.
"""

from collections.abc import Sequence

from app.features.news.claim_text import normalize, number_in, numbers_of, same_numbers


def numbers_in(text: str) -> set[float]:
    """Все числа текста в сравнимом виде (`claim_text.numbers_of`).

    Нужны для сверки языковых версий между собой: цена, дата и объём
    контекста обязаны совпасть, даже если фразы разные.
    """
    return numbers_of(text)


def versions_agree(russian: str, english: str, sources: Sequence[str] = ()) -> bool:
    """Согласуются ли языковые версии по числам.

    Проверка детерминированная и обязательная: версии пишутся раздельно, и
    единственное, что удерживает их вместе, — общий пакет фактов. Если
    числа разошлись, значит одна из версий что-то досочинила.

    Число, которого нет во второй версии, допустимо, если оно стоит в
    источниках пакета: версии вправе выбрать из пакета разные подробности.
    Замер 13 октября: черновик о Character.AI падал, потому что русская
    версия назвала возраст подростка из иска, а английская — нет, хотя в
    источнике он есть.
    """
    left, right = numbers_in(russian), numbers_in(english)
    if not left or not right:
        return True
    # Совпадать обязаны числа меньшей версии: английская заметка бывает
    # короче и не повторяет всех подробностей, но выдумывать новые не вправе.
    smaller, larger = (left, right) if len(left) <= len(right) else (right, left)
    evidence = [normalize(text) for text in sources]
    return all(
        same_numbers({value}, larger) or any(number_in(value, text) for text in evidence)
        for value in smaller
    )
