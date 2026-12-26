"""Качество текста: то, что можно измерить, а не обсудить.

Числа, и каждое отвечает на свой вопрос. **Доля подтверждённых утверждений** —
насколько тексту можно верить. **Самый длинный дословный отрывок** — не
переписан ли источник подряд. **Читаемость** — не превратилась ли заметка в
стену.

Ни одно из них не оценивает модель. Оценка качества моделью — это оценка
сочинением сочинения: та же способность, что породила текст, найдёт его
удачным.

**Про меру списывания пришлось передумать, и вот почему.** Сначала считалась
доля общих кусков из пяти слов. На живой статье она дала 0.20 при пороге 0.15,
и я посмотрел, из чего она складывается: «5 per million input tokens»,
«amazon bedrock and google cloud vertex ai», «amodei chief executive of
anthropic», «changes the economics of inference». Все до единого совпадения —
это цены, названия продуктов, имя с должностью и та самая цитата, которую
правила требуют переносить **дословно**. Мера наказывала ровно за точность.

Запрещён же не повтор факта, а пересказ **подряд**, и меряется теперь он:
самая длинная непрерывная цепочка слов, совпавшая с источником. Прямая речь
из счёта исключается — её дословность обязательна и проверяется отдельно.
"""

import re
from dataclasses import dataclass
from typing import Final

from app.core.config import settings
from app.features.news.claim_text import normalize
from app.features.news.claims import Verdict

#: Длина куска, которым ищется совпадение с источником. Пять слов — это
#: фраза: случайное совпадение по пяти словам подряд практически исключено, а
#: четыре встречаются в любом тексте про одно и то же.
SHINGLE: Final = 5

#: Кавычки всех видов: прямая речь из счёта списывания исключается.
_QUOTED_RE: Final = re.compile(r"[«\"“”„][^«»\"“”„]{8,}[»\"“”]")

#: Сколько предложений подряд считается стеной. Новость читают с экрана, и
#: абзац на десять предложений на нём не читается вовсе.
MAX_SENTENCES: Final = 6

#: Граница длинного предложения в словах.
LONG_SENTENCE: Final = 34

_SENTENCE_RE: Final = re.compile(r"[.!?…]+\s")
_HEADING_RE: Final = re.compile(r"^#{1,6}\s", re.MULTILINE)
_BULLET_RE: Final = re.compile(r"^\s*[-*]\s", re.MULTILINE)


def _shingles(text: str, size: int = SHINGLE) -> set[str]:
    """Все подряд идущие куски из `size` слов."""
    words = normalize(text).split()
    if len(words) < size:
        return set()
    return {" ".join(words[index : index + size]) for index in range(len(words) - size + 1)}


def similarity_to_source(body: str, sources: list[str]) -> float:
    """Доля текста, дословно совпадающая с источниками.

    Не метафора, а число: пересказ источника подряд запрещён, и запрет должен
    быть проверяемым. Считается по кускам из пяти слов — цитата в кавычках
    даст совпадение честно, а пересказ своими словами не даст.
    """
    mine = _shingles(body)
    if not mine:
        return 0.0
    theirs: set[str] = set()
    for text in sources:
        theirs |= _shingles(text)
    return round(len(mine & theirs) / len(mine), 4)


def longest_verbatim(body: str, sources: list[str]) -> int:
    """Самая длинная цепочка слов, переписанная из источника подряд.

    Прямая речь выброшена до подсчёта: цитата обязана совпадать дословно, и
    считать её списыванием значит требовать от автора неточности.

    Считается скользящим окном, а не динамическим программированием: тексты
    короткие, а понятность здесь важнее пары миллисекунд.
    """
    clean = _QUOTED_RE.sub(" ", body)
    words = normalize(clean).split()
    if not words:
        return 0
    haystacks = [normalize(text) for text in sources]

    longest = 0
    for start in range(len(words)):
        # Продолжаем ровно до тех пор, пока цепочка ещё встречается: как
        # только оборвалась, дальше от этого начала смотреть нечего.
        for end in range(start + longest + 1, len(words) + 1):
            chunk = " ".join(words[start:end])
            if not any(chunk in text for text in haystacks):
                break
            longest = end - start
    return longest


def readability(body: str) -> float:
    """Насколько текст читается с экрана — от нуля до единицы.

    Меряется формой, а не смыслом: доля длинных предложений, самый длинный
    абзац, наличие заголовков и списков. Это не литературная оценка, а
    проверка, что заметка не превратилась в стену.
    """
    plain = _HEADING_RE.sub("", body)
    sentences = [item for item in _SENTENCE_RE.split(plain) if item.strip()]
    if not sentences:
        return 0.0

    long_share = sum(1 for item in sentences if len(item.split()) > LONG_SENTENCE) / len(sentences)
    blocks = [block for block in plain.split("\n\n") if block.strip()]
    longest = max((len(_SENTENCE_RE.split(block)) for block in blocks), default=1)
    wall = min(longest / MAX_SENTENCES, 1.0)
    structured = bool(_HEADING_RE.search(body)) and bool(_BULLET_RE.search(body))

    score = 1.0 - 0.45 * long_share - 0.35 * max(0.0, wall - 1.0 + 0.5)
    return round(min(1.0, max(0.0, score + (0.15 if structured else 0.0))), 4)


def _number(raw: dict[str, object], key: str) -> float:
    """Число из словаря состояния; отсутствующее и чужое считается нулём."""
    value = raw.get(key)
    return float(value) if isinstance(value, int | float) else 0.0


@dataclass(frozen=True, slots=True)
class Quality:
    """Разбор качества черновика."""

    supported_share: float
    similarity: float
    verbatim: int
    readability: float
    claims_total: int
    unsupported: int
    conflicting: int
    #: Сколько утверждений проверить было нечем. Считается отдельно, потому
    #: что это не брак и не заслуга, а мера того, сколько в тексте сказано
    #: такого, что нельзя ни подтвердить, ни опровергнуть.
    uncheckable: int = 0

    @property
    def fatal(self) -> str | None:
        """Причина немедленного отказа, если она есть.

        Противоречие источнику — именно такая причина. Текст, спорящий с тем,
        на что ссылается, не чинится доработкой: доработка уберёт спорное
        утверждение, но останется вопрос, откуда оно взялось.
        """
        if self.conflicting:
            return "conflicting_claims"
        if self.verbatim > settings.news_max_verbatim_words:
            return "too_close_to_source"
        if self.similarity > settings.news_max_similarity:
            return "copied_wholesale"
        if self.supported < settings.news_min_supported_claims:
            return "too_few_facts"
        if self._nothing_checkable:
            return "mostly_unverifiable"
        return None

    @property
    def supported(self) -> int:
        """Сколько утверждений подтвердилось источником."""
        return round(self.supported_share * self.claims_total)

    @property
    def _nothing_checkable(self) -> bool:
        """В тексте почти нечего проверять.

        Порог высокий намеренно. Через языковую границу дословно сверяются
        только числа, даты и имена, поэтому у русской статьи об английском
        источнике непроверяемых предложений **большинство** — замер на живом
        прогоне дал 67% при трёх подтверждённых фактах, и это нормальный
        текст, а не подозрительный. Первая редакция порога стояла на половине
        и отвергала именно такие статьи.

        Настоящую пустую болтовню ловит не эта проверка, а требование к числу
        подтверждённых фактов: у текста из общих слов подтверждать нечего.
        """
        seen = self.claims_total + self.uncheckable
        return seen > 0 and self.uncheckable / seen > settings.news_max_unverifiable

    @property
    def verdict(self) -> str:
        """Что делать с черновиком: `pass`, `revise` или `fail`."""
        if self.fatal is not None:
            return "fail"
        if self.supported_share >= settings.news_claims_pass:
            return "pass"
        if self.supported_share >= settings.news_claims_revise:
            return "revise"
        return "fail"

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> "Quality":
        """Восстанавливает разбор из состояния графа.

        Через состояние графа ездят только объявленные поля, и объект в нём
        не выживает: LangGraph отбрасывает всё, чего нет в схеме состояния.
        Поэтому качество едет словарём и собирается обратно здесь.
        """
        return cls(
            supported_share=_number(raw, "supported_share"),
            similarity=_number(raw, "similarity"),
            verbatim=int(_number(raw, "verbatim")),
            readability=_number(raw, "readability"),
            claims_total=int(_number(raw, "claims_total")),
            unsupported=int(_number(raw, "unsupported")),
            conflicting=int(_number(raw, "conflicting")),
            uncheckable=int(_number(raw, "uncheckable")),
        )

    def as_dict(self) -> dict[str, object]:
        """Разбор для журнала и для отчёта."""
        return {
            "supported_share": round(self.supported_share, 4),
            "similarity": round(self.similarity, 4),
            "verbatim": self.verbatim,
            "readability": round(self.readability, 4),
            "claims_total": self.claims_total,
            "unsupported": self.unsupported,
            "conflicting": self.conflicting,
            "uncheckable": self.uncheckable,
            "verdict": self.verdict,
        }


def assess(body: str, checked: Verdict, sources: list[str]) -> Quality:
    """Собирает оценку качества черновика целиком."""
    return Quality(
        supported_share=checked.share,
        similarity=similarity_to_source(body, sources),
        verbatim=longest_verbatim(body, sources),
        readability=readability(body),
        claims_total=checked.total,
        unsupported=len(checked.unsupported),
        conflicting=len(checked.conflicting),
        uncheckable=sum(1 for item in checked.checked if not item.counts),
    )
