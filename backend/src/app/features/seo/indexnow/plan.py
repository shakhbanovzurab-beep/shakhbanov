"""Что изменилось с последней отправки: разница карты сайта и журнала.

Чистая функция без базы и сети. На вход — адреса карты с их `lastmod` и
строки журнала, на выход — изменения и строки, чья проблема рассосалась.
Отсюда идемпотентность: повторный прогон без правок даёт пустой план, сколько
бы раз ни запускали публикацию.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from app.features.seo.indexnow.models import IndexNowUrl, UrlKind


@dataclass(frozen=True, slots=True)
class Change:
    """Одно изменение, о котором следует сообщить."""

    url: str
    kind: UrlKind
    lastmod: datetime | None
    why: str


@dataclass(frozen=True, slots=True)
class Plan:
    """Изменения и строки, которые больше не требуют внимания."""

    changes: list[Change]
    # Адрес, чьё ожидающее изменение потеряло смысл: страница вернулась к
    # уже отправленному состоянию или так и не дожила до отправки.
    settled: list[str]


def _live_change(url: str, lastmod: datetime | None, row: IndexNowUrl | None) -> Change | None:
    """Изменение адреса, который сейчас есть в карте."""
    if row is None or row.notified_kind is None:
        return Change(url, UrlKind.LIVE, lastmod, "новый адрес")
    if row.notified_kind == UrlKind.GONE:
        return Change(url, UrlKind.LIVE, lastmod, "адрес вернулся")
    if row.notified_lastmod != lastmod:
        return Change(url, UrlKind.LIVE, lastmod, "текст изменился")
    return None


def _gone_change(row: IndexNowUrl) -> Change | None:
    """Изменение адреса, которого в карте нет."""
    if row.notified_kind == UrlKind.LIVE:
        return Change(row.url, UrlKind.GONE, None, "адрес вышел из карты сайта")
    # Старый адрес из пакетной отправки дня переезда, который в прошлый раз
    # не прошёл сверку: он не в карте по определению и ждёт своей очереди.
    if row.pending_kind == UrlKind.GONE and row.notified_kind is None:
        return Change(row.url, UrlKind.GONE, None, "старый адрес ждёт отправки")
    return None


def build(current: Mapping[str, datetime | None], rows: Mapping[str, IndexNowUrl]) -> Plan:
    """Сводит карту сайта с журналом."""
    changes: list[Change] = []
    settled: list[str] = []
    for url, lastmod in current.items():
        row = rows.get(url)
        change = _live_change(url, lastmod, row)
        if change is not None:
            changes.append(change)
        elif row is not None and row.pending_kind is not None:
            settled.append(url)
    for url, row in rows.items():
        if url in current:
            continue
        change = _gone_change(row)
        if change is not None:
            changes.append(change)
        elif row.pending_kind is not None:
            settled.append(url)
    changes.sort(key=lambda item: item.url)
    return Plan(changes=changes, settled=sorted(settled))
