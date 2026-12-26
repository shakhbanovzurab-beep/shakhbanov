"""Сверка утверждений: прямая речь и то, кому источник её приписывает."""

import re
from typing import Final

from app.features.news.claim_text import normalize

#: Кавычки всех видов, которыми выделяют прямую речь.
_QUOTED_RE: Final = re.compile(r"[«\"“”„]([^«»\"“”„]{12,})[»\"“”]")

#: Имя собственное: слово с большой буквы или аббревиатура из прописных.
_NAME_RE: Final = re.compile(r"\b(?:[A-ZА-ЯЁ][\w.'-]{2,}|[A-Z]{2,})\b")


#: Сколько знаков цитаты сверяем. Длинную цитату издания режут по-разному, и
#: требовать дословного совпадения целиком — требовать невозможного.
QUOTE_WINDOW: Final = 120

#: В скольких словах от имени должно стоять приписываемое утверждение.
#: Сорок — это абзац: дальше него связь между именем и сказанным теряется, и
#: «по словам X» перестаёт что-либо значить.
ATTRIBUTION_WINDOW: Final = 40

#: Короче этого слово не различает утверждения: предлоги и служебные части
#: есть в любом тексте.
_CONTENT_WORD: Final = 4

#: Слова оформления ссылки. «По сообщению компании» и «according to the
#: announcement» ничего не утверждают — они обрамляют утверждение, — и
#: требовать их присутствия в источнике значит требовать совпадения оборотов,
#: а не фактов.
_FRAMING: Final[frozenset[str]] = frozenset({
    "announcement", "statement", "report", "reported", "release", "blog",
    "post", "said", "says", "stated", "according", "company", "official",
    "сообщение", "сообщению", "заявление", "заявлению", "релиз", "релизе",
    "компания", "компании", "сообщает", "заявил", "заявила", "словам",
})


def quoted_span(text: str) -> str:
    """Прямая речь внутри утверждения.

    Модель приносит цитату вместе с обрамлением — «сказал такой-то, „…“», — и
    сверять надо ровно то, что в кавычках. Без этого проверка искала в
    источнике фразу вместе со словами автора и не находила ничего.
    """
    found = _QUOTED_RE.search(text)
    return found.group(1) if found else text


def speakers(claim: str, normalized: dict[str, str]) -> list[str]:
    """Кого утверждение называет говорящим.

    Ключ, под которым модель кладёт имя, меняется от вызова к вызову:
    «speaker», «source», «person», «author». Перебирать известные имена ключей
    бессмысленно — их список никогда не будет полным, — поэтому в кандидаты
    идут все значения разбора, а к ним имена собственные из самого текста.
    """
    found = [normalize(value) for value in normalized.values() if isinstance(value, str)]
    found += [normalize(name) for name in _NAME_RE.findall(claim)]
    return [name for name in found if len(name) > _CONTENT_WORD]


def attributed(speaker: str, claim: str, haystack: str) -> bool:
    """Приписывает ли источник это утверждение этому говорящему.

    Мало найти имя в тексте — надо найти его **рядом** со сказанным. Живой
    пример, ради которого проверка и усилена: источник сообщал, что модель
    обучена на тех же данных, от лица компании, а заметка приписала это
    Амодеи, чья цитата была про экономику вывода. Имя в источнике есть,
    утверждение в источнике есть — но связи между ними нет.
    """
    words = normalize(haystack).split()
    spots = [index for index, word in enumerate(words) if speaker.split(maxsplit=1)[0] == word]
    if not spots:
        return False

    # Различающие слова утверждения: по ним ищется само сказанное. Служебные
    # и короткие отброшены — они есть рядом с любым именем.
    distinctive = {
        word
        for word in normalize(claim).split()
        if len(word) > _CONTENT_WORD and word not in speaker and word not in _FRAMING
    }
    if not distinctive:
        return True

    for spot in spots:
        near = set(words[max(0, spot - ATTRIBUTION_WINDOW) : spot + ATTRIBUTION_WINDOW])
        if distinctive & near:
            return True
    return False


def quote_in(quote: str, haystack: str) -> bool:
    """Встречается ли цитата дословно.

    Длинную цитату издания режут по-разному, поэтому сверяется начало: сто
    двадцать знаков дословного совпадения подделать пересказом нельзя.
    """
    needle = normalize(quoted_span(quote))[:QUOTE_WINDOW]
    return bool(needle) and needle in haystack
