"""Сверка утверждений: дата — цифрами, словами и как дата события."""

import re
from datetime import date


def parsed_date(raw: str) -> date | None:
    """Дата из разбора или None, если она не полная.

    Месяц без числа («ожидается в октябре») — законное утверждение, но
    проверить его разбором даты нечем: точки на календаре у него нет. Такое
    утверждение непроверяемо, а не ложно, и решает это вызывающий.
    """
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def date_in(raw: str, haystack: str, event_at: date | None) -> bool:
    """Совпадает ли дата с датой события или встречается в источнике."""
    parsed = parsed_date(raw)
    if parsed is None:
        month = month_of(raw)
        return month is not None and _month_in(*month, haystack, event_at)
    if event_at is not None and parsed == event_at:
        return True
    written = (
        parsed.isoformat(),
        f"{parsed.day} ",
        parsed.strftime("%d.%m.%Y"),
        parsed.strftime("%m/%d/%Y"),
    )
    return any(form in haystack for form in written[:1]) or _day_month(parsed, haystack)


def _day_month(parsed: date, haystack: str) -> bool:
    """Дата словами: «14 сентября», «september 14».

    Издания пишут дату прописью чаще, чем цифрами, и без этого сверка даты
    падала бы на самом обычном случае.
    """
    months_ru = (
        "января", "февраля", "марта", "апреля", "мая", "июня",
        "июля", "августа", "сентября", "октября", "ноября", "декабря",
    )
    months_en = (
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
    )
    day, month = parsed.day, months_en[parsed.month - 1]
    forms = (
        f"{day} {months_ru[parsed.month - 1]}",
        # Обе английские формы: «September 15» пишут в США, «15 September» —
        # почти везде остальном, и вторая встречается в технологической прессе
        # не реже. Проверено: без неё сверка даты падала на обычном случае.
        f"{month} {day}",
        f"{day} {month}",
        f"{month[:3]} {day}",
        f"{day} {month[:3]}",
    )
    return any(form in haystack for form in forms)


#: Основы названий месяцев: «августа», «августе», «август» сводятся к одной.
_MONTH_STEMS_RU = (
    "январ", "феврал", "март", "апрел", "ма[йяе]", "июн",
    "июл", "август", "сентябр", "октябр", "ноябр", "декабр",
)
_MONTHS_EN = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)

_MONTH_RE = re.compile(r"(\d{4})-(\d{2})")


def month_of(raw: str) -> tuple[int, int] | None:
    """Год и месяц из разбора вида «2024-08» — дата с точностью до месяца."""
    found = _MONTH_RE.fullmatch(raw.strip()[:7])
    if found is None:
        return None
    year, month = int(found.group(1)), int(found.group(2))
    return (year, month) if 1 <= month <= len(_MONTHS_EN) else None


def checkable(raw: str) -> bool:
    """Есть ли у даты точка на календаре: день или хотя бы месяц с годом."""
    return parsed_date(raw) is not None or month_of(raw) is not None


def _month_in(year: int, month: int, haystack: str, event_at: date | None) -> bool:
    """Месяц с годом словами: «august 2024», «aug 2024», «в августе 2024».

    Замер 13 октября: «В августе 2024 года Google заключила сделку…» не
    подтверждалось, хотя источник писал «in August 2024»: дату до месяца
    сверка не умела искать вовсе и браковала верное.

    Год события источник обычно не повторяет: «PCs are expected in October»
    в заметке осени 2026 года значит октябрь 2026-го. Поэтому месяц без года
    засчитывается только для года события. Английское «may» без года не
    засчитывается никогда: это чаще модальный глагол, чем месяц.
    """
    english = _MONTHS_EN[month - 1]
    russian = _MONTH_STEMS_RU[month - 1]
    forms = [
        rf"\b{english}\s+{year}\b",
        rf"\b{english[:3]}\s+{year}\b",
        rf"\b{russian}\w*\s+{year}\b",
        rf"\b{year}-{month:02d}\b",
    ]
    if event_at is not None and event_at.year == year:
        forms.append(rf"\b{russian}\w*\b")
        if english != "may":
            forms.append(rf"\b{english}\b")
    return any(re.search(form, haystack) for form in forms)
