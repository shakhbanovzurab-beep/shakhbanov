"""Ограничения T-50, клиент протокола, сверка ответа сайта и файл ключа — без базы."""

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import settings
from app.features.seo.indexnow import guard
from app.features.seo.indexnow.client import ENDPOINT, MAX_URLS_PER_REQUEST, Delivery, submit
from app.features.seo.indexnow.evidence import GONE, MOVED, Expectation
from app.features.seo.indexnow.keyfile import key_file_router
from app.features.seo.indexnow.verify import Page, absent, live
from tests.indexnow.conftest import KEY, SITE, FakeApi

URL = f"{SITE}/blog/x"


def _page(
    status: int = 200,
    *,
    location: str | None = None,
    header: str = "",
    meta: tuple[str, ...] = (),
    canonicals: tuple[str, ...] = (URL,),
) -> Page:
    return Page(status, location, header, meta, canonicals)


# --- Ограничения ---


@pytest.mark.usefixtures("production")
def test_production_is_allowed() -> None:
    assert guard.refusal() is None
    assert guard.indexnow_key() == KEY


@pytest.mark.usefixtures("production")
@pytest.mark.parametrize(
    ("field", "value", "fragment"),
    [
        ("allow_indexing", False, "ALLOW_INDEXING"),
        ("indexnow_key", None, "не задан"),
        ("indexnow_key", SecretStr(""), "не задан"),
        ("indexnow_key", SecretStr("short"), "не по протоколу"),
        ("indexnow_key", SecretStr("ключ-по-русски-123"), "не по протоколу"),
        ("site_url", "https://test.shakhbanov.org", "не боевой хост"),
        ("site_url", "http://shakhbanov.org", "не боевой хост"),
        ("site_url", "https://shakhbanov.org:8443", "не боевой хост"),
        ("site_url", "http://localhost", "не боевой хост"),
    ],
)
def test_every_condition_refuses_on_its_own(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: object,
    fragment: str,
) -> None:
    """Каждое условие T-50 по отдельности запрещает отправку."""
    monkeypatch.setattr(settings, field, value)
    refusal = guard.refusal()
    assert refusal is not None
    assert fragment in refusal


@pytest.mark.usefixtures("production")
def test_only_own_addresses_without_parameters() -> None:
    assert guard.owns(f"{SITE}/blog/x")
    assert guard.owns(SITE)
    assert not guard.owns("https://test.shakhbanov.org/blog/x")
    assert not guard.owns("https://shakhbanov.org.evil.example/blog/x")
    assert not guard.owns(f"{SITE}/blog?utm_source=x")
    assert not guard.owns(f"{SITE}/blog#comments")


def test_key_is_independent_of_secret_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ротация SECRET_KEY не меняет адрес ключевого файла."""
    monkeypatch.setattr(settings, "indexnow_key", SecretStr(KEY))
    monkeypatch.setattr(settings, "secret_key", SecretStr("first-secret"))
    before = guard.indexnow_key()
    monkeypatch.setattr(settings, "secret_key", SecretStr("rotated-secret"))
    assert guard.indexnow_key() == before


# --- Клиент протокола ---


async def _submit(api: FakeApi, urls: list[str]) -> tuple[Delivery, list[float]]:
    pauses: list[float] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    async with httpx.AsyncClient(transport=httpx.MockTransport(api.handle)) as client:
        return await submit(client, KEY, urls, sleep=sleep), pauses


@pytest.mark.usefixtures("production")
async def test_payload_follows_the_protocol() -> None:
    api = FakeApi()
    delivery, _ = await _submit(api, [URL])
    assert delivery.accepted
    assert api.payloads == [
        {
            "host": "shakhbanov.org",
            "key": KEY,
            "keyLocation": f"{SITE}/{KEY}.txt",
            "urlList": [URL],
        },
    ]


@pytest.mark.usefixtures("production")
async def test_temporary_failures_are_retried() -> None:
    api = FakeApi(statuses=[503, 429, 202])
    delivery, pauses = await _submit(api, [URL])
    assert delivery.accepted
    assert delivery.attempts == 3
    assert len(pauses) == 2


@pytest.mark.usefixtures("production")
async def test_retry_after_is_honoured() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(429, headers={"retry-after": "7"})

    pauses: list[float] = []

    async def sleep(seconds: float) -> None:
        pauses.append(seconds)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        delivery = await submit(client, KEY, [URL], sleep=sleep)
    assert not delivery.accepted
    assert not delivery.rejected
    assert pauses == [7.0, 7.0]


@pytest.mark.usefixtures("production")
@pytest.mark.parametrize("status", [400, 403, 422])
async def test_request_errors_are_not_retried(status: int) -> None:
    """Ответ про ключ или адреса повтор не исправит."""
    api = FakeApi(statuses=[status])
    delivery, pauses = await _submit(api, [URL])
    assert delivery.rejected
    assert len(api.payloads) == 1
    assert pauses == []


@pytest.mark.usefixtures("production")
async def test_network_errors_are_retried_then_reported() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("нет связи", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        delivery = await submit(client, KEY, [URL], sleep=_no_sleep)
    assert not delivery.accepted
    assert delivery.attempts == 3
    assert delivery.error is not None
    assert "ConnectError" in delivery.error


async def _no_sleep(seconds: float) -> None:
    del seconds


async def test_protocol_ceiling_is_enforced() -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(ValueError, match="не больше"):
            await submit(client, KEY, [URL] * (MAX_URLS_PER_REQUEST + 1))


def test_endpoint_is_the_shared_node() -> None:
    assert ENDPOINT == "https://api.indexnow.org/indexnow"


# --- Сверка ответа сайта ---


def test_live_page_passes() -> None:
    assert live(_page(), URL).ok


@pytest.mark.parametrize(
    "page",
    [
        _page(301, location=f"{SITE}/blog/y"),
        _page(404),
        _page(header="noindex, nofollow"),
        _page(meta=("noindex, follow",)),
        _page(meta=("none",)),
        _page(canonicals=(f"{SITE}/blog/other",)),
        _page(canonicals=()),
        _page(canonicals=(URL, URL)),
    ],
)
def test_live_page_problems_are_caught(page: Page) -> None:
    check = live(page, URL)
    assert not check.ok
    assert check.detail


def test_removal_needs_the_expected_answer() -> None:
    removed = Expectation(GONE, noindex_ok=False, reason="снят")
    assert absent(_page(404), removed).ok
    assert absent(_page(410), removed).ok
    assert not absent(_page(200), removed).ok


def test_move_needs_a_location() -> None:
    moved = Expectation(MOVED, noindex_ok=False, reason="слаг сменился")
    assert absent(_page(301, location=f"{SITE}/blog/y"), moved).ok
    assert absent(_page(308, location=f"{SITE}/blog/y"), moved).ok
    assert not absent(_page(301), moved).ok


def test_noindex_counts_only_where_allowed() -> None:
    closed = _page(meta=("noindex",))
    assert absent(closed, Expectation(frozenset(), noindex_ok=True, reason="закрыт")).ok
    assert not absent(closed, Expectation(GONE, noindex_ok=False, reason="снят")).ok


def test_contradiction_is_never_sent() -> None:
    wrong = Expectation(GONE, noindex_ok=False, reason="—", contradiction="опубликован")
    check = absent(_page(404), wrong)
    assert not check.ok
    assert check.detail == "опубликован"


# --- Файл ключа ---


async def _key_client() -> AsyncClient:
    app = FastAPI()
    app.include_router(key_file_router(KEY))
    return AsyncClient(transport=ASGITransport(app=app), base_url=SITE)


@pytest.mark.usefixtures("production")
async def test_key_file_is_served_on_production() -> None:
    async with await _key_client() as client:
        response = await client.get(f"/{KEY}.txt")
        head = await client.head(f"/{KEY}.txt")
    assert response.status_code == 200
    assert response.text == KEY
    assert response.headers["content-type"].startswith("text/plain")
    assert head.status_code == 200


@pytest.mark.usefixtures("production")
@pytest.mark.parametrize(
    ("field", "value"),
    [("allow_indexing", False), ("site_url", "https://test.shakhbanov.org")],
)
async def test_key_file_is_hidden_outside_production(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: object,
) -> None:
    """Непродакшен ключ не показывает (T-02, G-01)."""
    monkeypatch.setattr(settings, field, value)
    async with await _key_client() as client:
        response = await client.get(f"/{KEY}.txt")
    assert response.status_code == 404
    assert KEY not in response.text
