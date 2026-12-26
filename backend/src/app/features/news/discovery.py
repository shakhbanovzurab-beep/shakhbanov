"""Обнаружение: опрос лент и превращение их записей в кандидатов.

Шаг намеренно тупой. Здесь не решается, новость ли это и важна ли она, — здесь
только собирается то, о чём стоит задать этот вопрос. Всё, что можно решить
без чтения страницы, решают дешёвые отсевы дальше по конвейеру; всё, что
требует модели, не случается на этом этапе вовсе.

Опрос условный: лента отдаёт тело, только если с прошлого раза что-то
изменилось. При двух сотнях лент и опросе раз в четверть часа это разница
между девятнадцатью тысячами загрузок в сутки и несколькими сотнями.
"""

import html as html_entities
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import urlsplit

import anyio.to_thread
import feedparser
import httpx
from defusedxml.ElementTree import fromstring as parse_xml

from app.core.logging import get_logger
from app.features.news.fetch import BlockedError, FetchError, fetch
from app.features.news.filters import canonical_url
from app.shared.content import excerpt
from app.shared.enums import FeedKind

log = get_logger(__name__)

#: Длина лида, который берём из ленты. Больше не нужно: лид участвует в
#: сравнении на близость и в кластеризации, а не в чтении.
SUMMARY_LIMIT: Final = 600

#: Длина заголовка. Колонка в базе шире, обрезка здесь — про заведомо кривые
#: ленты, где в заголовок уезжает вся статья.
TITLE_LIMIT: Final = 480

#: Записей из одной ленты за опрос. Ленты с историей за год существуют, и
#: тащить их целиком на каждый опрос незачем: нас интересует голова.
MAX_ITEMS: Final = 60

#: После стольких провалов подряд лента считается сломанной и отключается —
#: не удаляется, чтобы человек увидел причину и решил сам.
MAX_FAILURES: Final = 12

#: Пространство имён карты сайта. Разбирается вручную, без feedparser: карта
#: сайта не лента, и записи в ней устроены иначе.
_SITEMAP_NS: Final = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

#: Записи карты сайта старше этого не берём. Отсечка не про свежесть новости —
#: про неё судит отдельный фильтр на двух сутках, — а про первый опрос: у
#: карты нет головы, она перечисляет сайт целиком, и без окна первый же заход
#: притащил бы несколько сотен страниц за всю историю издания.
#:
#: Неделя, а не двое суток: дата в карте — время правки страницы, и ставят её
#: пачками. У Anthropic самая свежая запись отставала от текущего дня на трое
#: с лишним суток, хотя новости выходили.
SITEMAP_WINDOW: Final = timedelta(days=7)

#: Дальше удваивать незачем: потолок в сутки достигается много раньше.
_MAX_DOUBLINGS: Final = 12

#: Задержка растёт вдвое с каждым провалом, но не дольше суток: мёртвую ленту
#: незачем дёргать каждые пятнадцать минут, а ожившую — терять на неделю.
MAX_BACKOFF: Final = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class FeedItem:
    """Запись ленты после чистки — но до всякой оценки."""

    url: str
    title: str
    summary: str | None
    published_at: datetime | None

    @property
    def text(self) -> str:
        """Заголовок с лидом: то, на чём считаются отпечаток и близость."""
        return f"{self.title} {self.summary or ''}".strip()


@dataclass(frozen=True, slots=True)
class Poll:
    """Чем закончился опрос одной ленты."""

    items: list[FeedItem]
    etag: str | None
    modified: str | None
    unchanged: bool
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _plain(raw: str, limit: int) -> str:
    """Текст без разметки и сущностей, обрезанный по границе слова.

    Ленты кладут в заголовок и лид что угодно: разметку, сущности, обрывки
    скриптов. Дальше этот текст уедет в промт, поэтому разметка снимается
    здесь, у входа, а не там, где о ней забудут.
    """
    return excerpt(html_entities.unescape(raw), limit)


def _moment(entry: dict[str, Any]) -> datetime | None:
    """Дата записи, если лента её дала и она разобралась.

    Берём разобранную структуру, а не строку: в лентах встречаются все
    мыслимые написания даты, и feedparser уже знает про них больше, чем стоит
    знать нам.
    """
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if not parsed:
            continue
        try:
            year, month, day, hour, minute, second = (int(part) for part in parsed[:6])
            return datetime(year, month, day, hour, minute, second, tzinfo=UTC)
        except (TypeError, ValueError):
            continue
    return None


def _entry(entry: dict[str, Any]) -> FeedItem | None:
    """Запись ленты или None, если в ней нет главного — адреса и заголовка."""
    link = (entry.get("link") or "").strip()
    title = _plain(entry.get("title") or "", TITLE_LIMIT)
    if not link or not title:
        return None

    raw_summary = entry.get("summary") or ""
    if not raw_summary:
        contents = entry.get("content") or []
        raw_summary = contents[0].get("value", "") if contents else ""

    summary = _plain(raw_summary, SUMMARY_LIMIT) if raw_summary else ""
    try:
        url = canonical_url(link)
    except ValueError:
        return None

    return FeedItem(
        url=url,
        title=title,
        summary=summary or None,
        published_at=_moment(entry),
    )


def parse(raw: bytes) -> list[FeedItem]:
    """Разбирает тело ленты.

    Разбор блокирующий и заметно дороже сетевого ожидания, поэтому вызывается
    из потока — см. `parse_async`. Эта функция синхронная нарочно: её удобно
    звать из тестов и из разбора сохранённого тела.
    """
    parsed = feedparser.parse(raw)
    items: list[FeedItem] = []
    for entry in parsed.get("entries", [])[:MAX_ITEMS]:
        item = _entry(dict(entry))
        if item is not None:
            items.append(item)
    return items


async def parse_async(raw: bytes) -> list[FeedItem]:
    """Разбор в отдельном потоке: он упирается в процессор, а не в сеть."""
    return await anyio.to_thread.run_sync(parse, raw)


def title_from_url(url: str) -> str:
    """Черновой заголовок из адреса.

    Нужен там, где заголовка неоткуда взять, — в карте сайта его нет. Это
    затычка до чтения страницы, и она честно выглядит как затычка: настоящий
    заголовок поставит шаг чтения, когда дойдёт до этого адреса.
    """
    tail = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    words = tail.replace("_", "-").replace(".html", "").split("-")
    return " ".join(word for word in words if word).strip() or url


def parse_sitemap(raw: bytes, prefix: str | None, now: datetime | None = None) -> list[FeedItem]:
    """Разбирает карту сайта как источник обнаружения.

    Так читаются издатели без ленты. Anthropic — тот самый случай: RSS у него
    нет ни по одному адресу, а источник первого уровня по нашей теме.

    Отбор идёт по разделу и по дате правки: карта перечисляет весь сайт, и без
    этих двух условий в кандидаты уехали бы страница тарифов и документация.
    """
    moment = now or datetime.now(UTC)
    try:
        root = parse_xml(raw)
    except Exception:  # noqa: BLE001 — чужой XML, разбирать причину незачем
        return []

    items: list[FeedItem] = []
    for node in root.iter(f"{_SITEMAP_NS}url"):
        loc = node.findtext(f"{_SITEMAP_NS}loc")
        if not loc or (prefix and not urlsplit(loc).path.startswith(prefix)):
            continue
        raw_date = node.findtext(f"{_SITEMAP_NS}lastmod")
        changed = _iso(raw_date) if raw_date else None
        if changed is None or moment - changed > SITEMAP_WINDOW:
            continue
        items.append(
            FeedItem(
                url=canonical_url(loc),
                title=title_from_url(loc),
                summary=None,
                published_at=changed,
            ),
        )
    items.sort(key=lambda item: item.published_at or moment, reverse=True)
    return items[:MAX_ITEMS]


def _iso(raw: str) -> datetime | None:
    """Дата карты сайта: ISO 8601, но без обещаний про часовой пояс.

    Пояс в карте необязателен, а сравнивать наивное время с временем в поясе
    Python не даёт. Отсутствующий пояс считаем UTC — карты сайта пишут по
    Гринвичу, и ошибка в несколько часов на окне в трое суток ничего не
    решает.
    """
    try:
        parsed = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


async def poll(
    url: str,
    *,
    client: httpx.AsyncClient,
    kind: FeedKind = FeedKind.RSS,
    prefix: str | None = None,
    etag: str | None = None,
    modified: str | None = None,
) -> Poll:
    """Опрашивает одну ленту.

    Ошибки не выбрасываются наружу: одна упавшая лента из двух сотен — это
    обычный день, а не сбой прогона. Она возвращается полем `error`, и решение
    принимает вызывающий.
    """
    try:
        got = await fetch(url, client=client, etag=etag, modified=modified)
    except BlockedError as exc:
        log.warning("news_feed_blocked", url=url, error=str(exc))
        return Poll([], etag, modified, unchanged=False, error=f"запрещён: {exc}")
    except (FetchError, httpx.HTTPError) as exc:
        return Poll([], etag, modified, unchanged=False, error=str(exc) or type(exc).__name__)

    if got.unchanged:
        return Poll([], etag, modified, unchanged=True)
    if got.status >= httpx.codes.BAD_REQUEST:
        return Poll([], etag, modified, unchanged=False, error=f"ответ {got.status}")

    if kind is FeedKind.SITEMAP:
        items = await anyio.to_thread.run_sync(parse_sitemap, got.body, prefix)
    else:
        items = await parse_async(got.body)
    if not items:
        # Пустая лента не ошибка: издатель мог ничего не выпустить. Ошибкой
        # это станет, только если повторится много раз подряд, — и это видно
        # по `last_item_at`, а не по одному опросу.
        log.info("news_feed_empty", url=url, bytes=len(got.body))
    return Poll(items, got.etag or etag, got.modified or modified, unchanged=False)


def backoff(failure_streak: int, base: int) -> timedelta:
    """Через сколько опрашивать ленту после провалов.

    Удвоение с потолком: сломанный источник не должен занимать очередь, но и
    выпадать из опроса навсегда после сетевой икоты тоже не должен.
    """
    if failure_streak <= 0:
        return timedelta(seconds=base)
    # Показатель ограничен до возведения в степень: лента, падающая неделю,
    # набирает сотни провалов, и 2**200 — это не большая задержка, а
    # переполнение при переводе в интервал.
    steps = min(failure_streak, _MAX_DOUBLINGS)
    return min(timedelta(seconds=base * 2**steps), MAX_BACKOFF)
