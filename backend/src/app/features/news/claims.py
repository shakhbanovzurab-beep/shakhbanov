"""Сверка утверждений с источником — кодом, а не моделью.

Разложить текст на атомы модель умеет; проверить их — нет, и доверять ей это
нельзя по существу: проверку фактов нельзя поручать той же способности,
которая эти факты сочиняет. Модель, спрошенная «подтверждается ли», отвечает
«да» охотнее, чем следовало бы, и делает это убедительно.

Поэтому здесь ни одного вызова: цитата ищется подстрокой, число сравнивается
со значением и единицей, дата разбирается и сверяется. Допуск нулевой. Если
в источнике «1,2 триллиона», а в тексте «около 1,3 триллиона» — это не
округление, это другое число.

**Причинные утверждения не проверяются вовсе.** «Это приведёт к падению цен» —
суждение, а не факт, и подтвердить его нечем. Такие утверждения допустимы
только как явно приписанное мнение; в фактической части они означают
доработку.

**Через языковую границу дословная сверка невозможна, и это признаётся
прямо.** Статья пишется по-русски, источник почти всегда английский. Числа,
даты и имена переживают перевод и проверяются как есть — единицы измерения
сверяются по смыслу, а не по написанию. Пересказанное же предложение в
английском тексте не встречается, каким бы верным оно ни было. Такое
утверждение помечается непроверяемым, а не неподтверждённым: разница
принципиальная, потому что неподтверждённое **удаляется**, и без этого
различия машина вырезала бы из собственных верных статей всё, кроме цифр.
"""

from dataclasses import dataclass
from datetime import date

from app.features.news.claim_dates import checkable, date_in
from app.features.news.claim_quotes import attributed, quote_in, speakers
from app.features.news.claim_text import amount, normalize, number_in, unit_holds
from app.features.news.claim_values import (
    asserted,
    comparable,
    has_figure,
    sourced,
    translated,
)
from app.shared.enums import NewsClaimKind, NewsClaimStatus


@dataclass(frozen=True, slots=True)
class Checked:
    """Утверждение после сверки."""

    kind: NewsClaimKind
    text: str
    normalized: dict[str, str]
    status: NewsClaimStatus
    evidence_id: str | None
    note: str | None = None

    @property
    def counts(self) -> bool:
        """Учитывается ли утверждение в доле подтверждённых.

        Причинные и непроверяемые в знаменатель не идут: доля должна мерить
        работу проверки, а не долю суждений в тексте.
        """
        return self.status is not NewsClaimStatus.UNCHECKABLE


class Verifier:
    """Сверка утверждений с сохранёнными текстами источников."""

    def __init__(self, sources: dict[str, str], event_at: date | None = None) -> None:
        #: Идентификатор доказательства → нормализованный текст. Нормализуем
        #: один раз: утверждений десятки, источников единицы.
        self._sources = {key: normalize(text) for key, text in sources.items()}
        self._event_at = event_at

    def check(self, kind: NewsClaimKind, text: str, normalized: dict[str, str]) -> Checked:
        """Проверяет одно утверждение и говорит, чем оно подтверждено."""
        if kind is NewsClaimKind.CAUSAL:
            # Суждение о причинах проверить нечем ни человеку, ни машине.
            # Оно не «не подтверждено» — оно вне проверки, и смешивать это с
            # выдуманным числом нельзя.
            return Checked(kind, text, normalized, NewsClaimStatus.UNCHECKABLE, None, "суждение")

        if kind is not NewsClaimKind.DATE and normalized.get("date"):
            # Разбор называет дату — значит, утверждение о дате, как бы род ни
            # назвали. Числовая проверка её не берёт: в «14 сентября 2026
            # года» она видит число 14 с единицей «сентября», не находит такой
            # пары в источнике и объявляет неподтверждённым то, что сверяется
            # разбором даты за один шаг.
            kind = NewsClaimKind.DATE

        if kind is NewsClaimKind.DATE and not checkable(normalized.get("date", "")):
            if has_figure(normalized.get("value", "")):
                # Дата неточная («в 2025 году»), но число в утверждении есть, и
                # оно проверяется как число: иначе сумма уходила бы в статью
                # под видом непроверяемой даты.
                kind = NewsClaimKind.NUMBER
            else:
                # Дата без числа и месяца: «ожидается осенью», «в 2027 году».
                # Утверждение законное, но точки на календаре у него нет.
                return Checked(
                    kind,
                    text,
                    normalized,
                    NewsClaimStatus.UNCHECKABLE,
                    None,
                    "дата без числа",
                )

        if kind in (NewsClaimKind.NUMBER, NewsClaimKind.SPEC) and not has_figure(
            f"{text} {normalized.get('value', '')}",
        ):
            # Числа в утверждении нет — только цифры в названиях («Altair-1»)
            # или ни одной: «Meta сообщила: …» модель тоже размечала числом.
            # Сверять такое как число значит забраковать верное.
            kind = NewsClaimKind.ENTITY

        numeric = self._numeric(kind, text, normalized)
        if numeric is not None:
            return numeric

        found = self._find(kind, text, normalized)
        if found is not None:
            return Checked(kind, text, normalized, NewsClaimStatus.SUPPORTED, found)
        if self._across_languages(kind, text, normalized):
            return Checked(
                kind,
                text,
                normalized,
                NewsClaimStatus.UNCHECKABLE,
                None,
                "перевод источника",
            )
        return Checked(kind, text, normalized, NewsClaimStatus.UNSUPPORTED, None)

    def _numeric(
        self,
        kind: NewsClaimKind,
        text: str,
        normalized: dict[str, str],
    ) -> Checked | None:
        """Проверка утверждения слабого рода, в котором есть число.

        Наблюдение с живого прогона: проверяющий называет «entity» целое
        предложение с ценой и объёмом контекста, а языковая поблажка такое
        утверждение прощает. Так выдуманное число уходит в статью под видом
        непроверяемого пересказа, и ошибка в разметке рода становится
        способом обойти проверку.

        Роды, у которых своя строгая проверка, сюда не попадают: дата и цитата
        содержат цифры по природе, и подменять их проверку числовой значило бы
        ослабить, а не усилить.

        Число перевод переживает, поэтому поблажки здесь нет: не нашлось в
        источнике — значит не подтверждено.
        """
        strict = (
            NewsClaimKind.NUMBER,
            NewsClaimKind.SPEC,
            NewsClaimKind.DATE,
            NewsClaimKind.QUOTE,
        )
        if kind in strict:
            return None
        if not has_figure(f"{text} {normalized.get('value', '')}"):
            return None
        as_number = NewsClaimKind.NUMBER
        for key, haystack in self._sources.items():
            if self._number_holds(text, normalized, haystack):
                return Checked(as_number, text, normalized, NewsClaimStatus.SUPPORTED, key)
        return Checked(
            as_number,
            text,
            normalized,
            NewsClaimStatus.UNSUPPORTED,
            None,
            "число не найдено",
        )

    def _across_languages(
        self,
        kind: NewsClaimKind,
        text: str,
        normalized: dict[str, str],
    ) -> bool:
        """Не подтвердилось ли утверждение из-за языковой границы.

        Числа и даты переживают перевод, поэтому их неподтверждение — это
        неподтверждение, а не языковой барьер.

        Цитата тоже не прощается, и это важнее прочего: выдуманная цитата —
        худшая из подделок, и оставить ей лазейку «не проверить из-за языка»
        нельзя. Автору велено брать цитату из пакета дословно, а пакет собран
        на языке источника; кто хочет говорить по-русски — пусть излагает
        косвенной речью, без кавычек.
        """
        strict = (
            NewsClaimKind.NUMBER,
            NewsClaimKind.SPEC,
            NewsClaimKind.DATE,
            NewsClaimKind.QUOTE,
        )
        if kind in strict:
            return False
        if not self._sources:
            return False
        # Названное перевод переживает. Если разбор называет хоть что-то, что
        # в источнике вообще можно искать, спрос с утверждения обычный: не
        # нашлось — значит не нашлось, а не «мешает язык». Иначе выдуманная
        # компания пряталась бы за переводом.
        names = asserted(normalized)
        if names and any(comparable(names, text) for text in self._sources.values()):
            return False
        return all(translated(text, haystack) for haystack in self._sources.values())

    def _find(self, kind: NewsClaimKind, text: str, normalized: dict[str, str]) -> str | None:
        """Идентификатор доказательства, подтверждающего утверждение."""
        for key, haystack in self._sources.items():
            if self._holds(kind, text, normalized, haystack):
                return key
        return None

    def _holds(
        self,
        kind: NewsClaimKind,
        text: str,
        normalized: dict[str, str],
        haystack: str,
    ) -> bool:
        """Подтверждает ли этот источник это утверждение."""
        if kind is NewsClaimKind.QUOTE:
            return quote_in(normalized.get("text") or text, haystack)
        if kind is NewsClaimKind.DATE:
            if not date_in(normalized.get("date", ""), haystack, self._event_at):
                return False
            # Число в утверждении о дате обязано совпасть тоже: прежде
            # проверялась одна дата, и «в августе 2024 года сделка на $5 млрд»
            # прошла бы при верном месяце и выдуманной сумме.
            return self._dated_number_holds(normalized, haystack)
        if kind in (NewsClaimKind.NUMBER, NewsClaimKind.SPEC):
            return self._number_holds(text, normalized, haystack)
        if kind is NewsClaimKind.ATTRIBUTION:
            return any(
                attributed(name, text, haystack) for name in speakers(text, normalized)
            )
        return self._named_holds(text, normalized, haystack)

    @staticmethod
    def _named_holds(text: str, normalized: dict[str, str], haystack: str) -> bool:
        """Подтверждено ли утверждение слабого рода — по названному в нём.

        Проверяется разбор, а не формулировка: код сверяет то, что модель
        выделила как содержание утверждения, и требует **каждое** названное.
        Формулировка — пересказ по определению, и требовать её дословно значит
        не подтвердить ни одного утверждения этого рода.

        Разбор без годных значений проверить нечем — тогда остаётся сверка
        предложением, и она же остаётся честным «не нашлось».
        """
        names = asserted(normalized)
        if not names:
            return normalize(text) in haystack
        searchable = comparable(names, haystack)
        if not searchable:
            # Названного нет ни одного, что можно было бы здесь искать: всё
            # названное — перевод. Это не «не подтвердилось», а «нечем
            # проверить», и решает это вызывающий.
            return False
        return all(sourced(name, haystack) for name in searchable)

    @staticmethod
    def _dated_number_holds(normalized: dict[str, str], haystack: str) -> bool:
        """Число из утверждения о дате — значение и единица, если они названы."""
        raw = normalized.get("value", "")
        if not has_figure(raw):
            return True
        value = amount(raw)
        unit = normalized.get("unit") or normalized.get("currency") or ""
        return value is not None and number_in(value, haystack) and unit_holds(unit, haystack)

    @staticmethod
    def _number_holds(text: str, normalized: dict[str, str], haystack: str) -> bool:
        """Число подтверждено, когда совпали и значение, и единица.

        Единица обязательна: «2 миллиона токенов» и «2 миллиона долларов» —
        разные утверждения, а числовая часть у них одна. Но сверяется она по
        смыслу, а не по написанию: статья на русском, источник на английском,
        и требовать дословного совпадения слова «токенов» значит не
        подтвердить ни одного числа.
        """
        value = amount(normalized.get("value") or text)
        if value is None or not number_in(value, haystack):
            return False
        return unit_holds(normalized.get("unit", "") or text, haystack)


@dataclass(frozen=True, slots=True)
class Verdict:
    """Итог сверки статьи целиком."""

    checked: list[Checked]

    @property
    def total(self) -> int:
        """Сколько утверждений вообще подлежало проверке."""
        return sum(1 for item in self.checked if item.counts)

    @property
    def supported(self) -> int:
        """Сколько подтвердилось."""
        return sum(1 for item in self.checked if item.status is NewsClaimStatus.SUPPORTED)

    @property
    def conflicting(self) -> list[Checked]:
        """Утверждения, которым источник прямо противоречит."""
        return [item for item in self.checked if item.status is NewsClaimStatus.CONFLICTING]

    @property
    def unsupported(self) -> list[Checked]:
        """Утверждения без опоры: их удаляют, а не смягчают."""
        return [item for item in self.checked if item.status is NewsClaimStatus.UNSUPPORTED]

    @property
    def share(self) -> float:
        """Доля подтверждённых среди проверяемых."""
        return self.supported / self.total if self.total else 0.0

    def as_dict(self) -> dict[str, object]:
        """Разбор для журнала и для отчёта о качестве."""
        return {
            "total": self.total,
            "supported": self.supported,
            "unsupported": len(self.unsupported),
            "conflicting": len(self.conflicting),
            "uncheckable": sum(1 for item in self.checked if not item.counts),
            "share": round(self.share, 4),
        }
