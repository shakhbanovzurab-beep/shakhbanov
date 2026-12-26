"""Сверка с ответом самого сайта перед отправкой.

Поисковику сообщается то, что он увидит, придя по адресу, а не то, что
записано в базе. Живой адрес обязан ответить 200 без редиректа, без
`noindex` в заголовке и в разметке и с canonical на самого себя (T-03).
Ушедший — тем ответом, которого ждёт объяснение из базы (`evidence`).

Несовпадение — не ошибка, а «ещё рано или что-то сломано»: кэш не сброшен,
выкат не закончен, страница отдаёт не то. Адрес остаётся в очереди с
описанием причины, и следующий прогон проверит его снова.
"""

from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Final

import httpx

from app.features.seo.indexnow.evidence import Expectation

# Голова страницы — в первых килобайтах; дальше читать незачем.
MAX_BODY_BYTES: Final = 512 * 1024
# Имена meta, которыми закрывают страницу от индекса (T-03).
_ROBOTS_NAMES: Final = frozenset({"robots", "googlebot", "bingbot", "yandex"})
_BLOCKING: Final = ("noindex", "none")


@dataclass(frozen=True, slots=True)
class Check:
    """Итог сверки: пустое `detail` — сошлось, иначе в нём причина."""

    detail: str | None = None

    @property
    def ok(self) -> bool:
        """Сошёлся ли ответ сайта с ожидаемым."""
        return self.detail is None


@dataclass(frozen=True, slots=True)
class Page:
    """То, что сайт ответил по адресу."""

    status: int
    location: str | None
    robots_header: str
    robots_meta: tuple[str, ...]
    canonicals: tuple[str, ...]

    @property
    def noindex(self) -> bool:
        """Закрыта ли страница от индекса заголовком или разметкой."""
        directives = [self.robots_header.lower(), *(item.lower() for item in self.robots_meta)]
        return any(word in text for text in directives for word in _BLOCKING)


class _Head(HTMLParser):
    """Собирает meta robots и link canonical из разметки."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.robots: list[str] = []
        self.canonicals: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Запоминает директивы индексации и канонический адрес."""
        found = {name.lower(): (value or "") for name, value in attrs}
        if tag == "meta" and found.get("name", "").lower() in _ROBOTS_NAMES:
            self.robots.append(found.get("content", ""))
        rel = found.get("rel", "").lower().split()
        if tag == "link" and "canonical" in rel:
            self.canonicals.append(found.get("href", ""))


async def fetch(client: httpx.AsyncClient, url: str) -> Page:
    """Запрашивает адрес без перехода по редиректам и разбирает голову страницы."""
    async with client.stream("GET", url) as response:
        body = bytearray()
        if response.status_code == httpx.codes.OK:
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) >= MAX_BODY_BYTES:
                    break
    head = _Head()
    head.feed(body.decode(response.encoding or "utf-8", "replace"))
    return Page(
        status=response.status_code,
        location=response.headers.get("location"),
        robots_header=", ".join(response.headers.get_list("x-robots-tag")),
        robots_meta=tuple(head.robots),
        canonicals=tuple(head.canonicals),
    )


def live(page: Page, url: str) -> Check:
    """Живой адрес: 200, индексируем, canonical на себя."""
    if page.status != httpx.codes.OK:
        return Check(f"ответ {page.status}, ожидался 200")
    if page.noindex:
        return Check("страница закрыта noindex")
    if page.canonicals != (url,):
        listed = ", ".join(page.canonicals) or "нет"
        return Check(f"canonical не на себя: {listed}")
    return Check()


def absent(page: Page, expected: Expectation) -> Check:
    """Ушедший адрес: ответ совпадает с тем, чем база объяснила уход."""
    if expected.contradiction is not None:
        return Check(expected.contradiction)
    if page.status in expected.statuses:
        if httpx.codes.is_redirect(page.status) and not page.location:
            return Check(f"ответ {page.status} без Location")
        return Check()
    if expected.noindex_ok and page.status == httpx.codes.OK and page.noindex:
        return Check()
    wanted = ", ".join(str(code) for code in sorted(expected.statuses))
    tail = " или 200 с noindex" if expected.noindex_ok else ""
    return Check(f"ответ {page.status}, ожидался {wanted or '—'}{tail} ({expected.reason})")


async def verify_live(client: httpx.AsyncClient, url: str) -> Check:
    """Запрос и сверка живого адреса; сбой сети — несовпадение, а не исключение."""
    try:
        return live(await fetch(client, url), url)
    except httpx.HTTPError as exc:
        return Check(f"сайт не ответил: {type(exc).__name__}")


async def verify_absent(client: httpx.AsyncClient, url: str, expected: Expectation) -> Check:
    """Запрос и сверка ушедшего адреса."""
    if expected.contradiction is not None:
        return Check(expected.contradiction)
    try:
        return absent(await fetch(client, url), expected)
    except httpx.HTTPError as exc:
        return Check(f"сайт не ответил: {type(exc).__name__}")
