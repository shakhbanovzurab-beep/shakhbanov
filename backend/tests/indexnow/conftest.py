"""Оснастка Гонца: боевые настройки, поддельный сайт и поддельный узел IndexNow.

Наружу тесты не ходят: и свой сайт, и узел протокола отвечают через
`httpx.MockTransport`. Сайт по умолчанию отвечает на любой адрес живой
страницей с canonical на саму себя; тест переопределяет ответ там, где ему
нужен уход, редирект или поломка.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.seo.indexnow.models import IndexNowUrl
from app.features.seo.indexnow.sync import IndexNowSync, Options, Report
from app.models import Post, User
from app.shared.enums import Locale
from tests.conftest import make_post

KEY = "0123456789abcdef0123456789abcdef"
SITE = "https://shakhbanov.org"


def page(url: str, *, robots: str | None = None, canonical: str | None = None) -> str:
    """HTML живой страницы с canonical и, при надобности, meta robots."""
    meta = f'<meta name="robots" content="{robots}">' if robots else ""
    return (
        f'<html><head>{meta}<link rel="canonical" href="{canonical or url}">'
        "</head><body>текст</body></html>"
    )


@dataclass
class FakeSite:
    """Свой сайт: живая страница по умолчанию, особые ответы — по адресу."""

    special: dict[str, httpx.Response] = field(default_factory=dict)
    seen: list[str] = field(default_factory=list)

    def answer(self, url: str, status: int, *, location: str | None = None) -> None:
        """Задаёт ответ без тела: 404, 410 или редирект."""
        headers = {"location": location} if location else {}
        self.special[url] = httpx.Response(status, headers=headers)

    def html(self, url: str, body: str, headers: dict[str, str] | None = None) -> None:
        """Задаёт 200 с особой разметкой или заголовками."""
        self.special[url] = httpx.Response(200, text=body, headers=headers or {})

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Отвечает на запрос сверки."""
        url = str(request.url)
        self.seen.append(url)
        found = self.special.get(url)
        if found is not None:
            return httpx.Response(found.status_code, headers=found.headers, content=found.content)
        return httpx.Response(200, text=page(url), headers={"content-type": "text/html"})


@dataclass
class FakeApi:
    """Узел IndexNow: записывает тела запросов и отвечает заданной очередью кодов."""

    statuses: list[int] = field(default_factory=list)
    payloads: list[dict[str, object]] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Принимает пачку."""
        self.payloads.append(json.loads(request.content))
        status = self.statuses.pop(0) if self.statuses else 200
        return httpx.Response(status, text="" if status < 400 else "отказ")

    @property
    def sent(self) -> set[str]:
        """Все адреса, когда-либо полученные узлом."""
        found: set[str] = set()
        for payload in self.payloads:
            urls = payload["urlList"]
            assert isinstance(urls, list)
            found.update(str(url) for url in urls)
        return found


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch) -> str:
    """Боевая конфигурация: индексация, ключ, хост, один язык."""
    monkeypatch.setattr(settings, "allow_indexing", True)
    monkeypatch.setattr(settings, "site_url", SITE)
    monkeypatch.setattr(settings, "indexnow_host", "shakhbanov.org")
    monkeypatch.setattr(settings, "indexnow_key", SecretStr(KEY))
    monkeypatch.setattr(settings, "indexnow_max_batch", 50)
    monkeypatch.setattr(settings, "enabled_locales", (Locale.RU,))
    return KEY


@pytest.fixture
def site() -> FakeSite:
    """Поддельный свой сайт."""
    return FakeSite()


@pytest.fixture
def api() -> FakeApi:
    """Поддельный узел IndexNow."""
    return FakeApi()


@dataclass
class Gonets:
    """Запуск сверки на поддельных сайте и узле."""

    session: AsyncSession
    site_client: httpx.AsyncClient
    api_client: httpx.AsyncClient
    pauses: list[float] = field(default_factory=list)

    async def _sleep(self, seconds: float) -> None:
        self.pauses.append(seconds)

    def sync(self) -> IndexNowSync:
        """Свежий экземпляр — со своим «сейчас», как у настоящего прогона."""
        return IndexNowSync(self.session, self.site_client, self.api_client, sleep=self._sleep)

    async def run(self, *, bulk: bool = False, legacy: bool = False) -> Report:
        """Один прогон сверки."""
        return await self.sync().run(Options(bulk=bulk, legacy=legacy))


@pytest.fixture
async def gonets(session: AsyncSession, site: FakeSite, api: FakeApi) -> AsyncIterator[Gonets]:
    """Гонец на поддельных клиентах."""
    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(site.handle)) as site_client,
        httpx.AsyncClient(transport=httpx.MockTransport(api.handle)) as api_client,
    ):
        yield Gonets(session, site_client, api_client)


async def journal_row(session: AsyncSession, url: str) -> IndexNowUrl | None:
    """Строка журнала по адресу."""
    row: IndexNowUrl | None = await session.scalar(
        select(IndexNowUrl).where(IndexNowUrl.url == url),
    )
    return row


async def seeded(gonets: Gonets, session: AsyncSession, author: User) -> Post:
    """Одна опубликованная статья и заведённый по ней журнал."""
    post = await make_post(session, author, slug="vector", title_ru="Вектор")
    report = await gonets.sync().seed()
    assert report.refused is None
    return post
