"""Проверка Cloudflare Turnstile на входе и при регистрации."""

from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.shared import turnstile

API = "/api/v1/auth"
CREDENTIALS = {
    "email": "human@example.com",
    "password": "Очень-Надёжный-Пароль-7",
    "display_name": "Человек",
    "accepted_terms": True,
}


class _Response:
    """Минимальный ответ httpx: только то, что читает проверка."""

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        """Cloudflare отвечает 200 и в случае отказа: вердикт лежит в теле."""
        return

    def json(self) -> dict[str, Any]:
        """Тело вердикта."""
        return self._payload


class _FakeClient:
    """Заглушка клиента, которую проверка создаёт вместо настоящего httpx."""

    payload: dict[str, Any] = {"success": True}  # noqa: RUF012 — общее состояние заглушки
    error: Exception | None = None
    sent: list[dict[str, Any]] = []  # noqa: RUF012 — сюда складываются запросы

    def __init__(self, **kwargs: Any) -> None:
        del kwargs
        # Проверка держит один клиент на процесс и спрашивает у него, не
        # закрыт ли он: заглушка обязана уметь отвечать на тот же вопрос.
        self.is_closed = False

    async def post(self, url: str, *, data: dict[str, Any]) -> _Response:
        """Запоминает поля формы и отдаёт заранее заданный вердикт."""
        del url
        type(self).sent.append(data)
        failure = type(self).error
        if failure is not None:
            raise failure
        return _Response(type(self).payload)

    async def aclose(self) -> None:
        """Закрывать нечего."""
        return


@pytest.fixture
def captcha_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Включает проверку: без секретного ключа она пропускает всех."""
    monkeypatch.setattr(settings, "turnstile_secret_key", SecretStr("test-secret"))


@pytest.fixture
def cloudflare(monkeypatch: pytest.MonkeyPatch) -> type[_FakeClient]:
    """Подменяет клиент внутри проверки, не трогая клиент самих тестов.

    Патчится имя в модуле httpx, а не метод класса: тестовый `client` — тоже
    `httpx.AsyncClient`, и подмена его метода сломала бы все запросы.
    """
    _FakeClient.payload = {"success": True, "action": "auth", "hostname": "shakhbanov.org"}
    _FakeClient.error = None
    _FakeClient.sent = []
    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    # Общий клиент живёт на процесс, поэтому между тестами он сбрасывается:
    # иначе первый тест зафиксировал бы заглушку для всех последующих.
    monkeypatch.setattr(turnstile, "_client_singleton", None)
    return _FakeClient


@pytest.mark.usefixtures("captcha_on")
async def test_register_without_token_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post(f"{API}/register", json=CREDENTIALS)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "captcha_required"


@pytest.mark.usefixtures("captcha_on")
async def test_register_passes_with_valid_token(
    client: httpx.AsyncClient,
    cloudflare: type[_FakeClient],
) -> None:
    response = await client.post(
        f"{API}/register",
        json={**CREDENTIALS, "captcha_token": "widget-token"},
    )

    assert response.status_code == 202
    assert cloudflare.sent[0]["response"] == "widget-token"
    assert cloudflare.sent[0]["secret"] == "test-secret"


@pytest.mark.usefixtures("captcha_on")
async def test_login_rejects_failed_verdict(
    client: httpx.AsyncClient,
    cloudflare: type[_FakeClient],
) -> None:
    cloudflare.payload = {"success": False, "error-codes": ["invalid-input-response"]}

    response = await client.post(
        f"{API}/login",
        json={"email": CREDENTIALS["email"], "password": "нужен-любой", "captcha_token": "x"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "captcha_expired"


@pytest.mark.usefixtures("captcha_on")
async def test_unavailable_cloudflare_does_not_open_the_door(
    client: httpx.AsyncClient,
    cloudflare: type[_FakeClient],
) -> None:
    cloudflare.error = httpx.ConnectError("нет связи")

    response = await client.post(
        f"{API}/login-code",
        json={"email": CREDENTIALS["email"], "captcha_token": "x"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "captcha_unavailable"


async def test_disabled_captcha_lets_requests_through(client: httpx.AsyncClient) -> None:
    """Без секретного ключа проверка не выполняется: локальная разработка и тесты."""
    assert settings.turnstile_secret_key is None

    response = await client.post(f"{API}/register", json=CREDENTIALS)

    assert response.status_code == 202


@pytest.mark.usefixtures("captcha_on")
async def test_verify_passes_client_ip_to_cloudflare(cloudflare: type[_FakeClient]) -> None:
    await turnstile.verify(
        "widget-token",
        action=turnstile.ACTION_AUTH,
        remote_ip="203.0.113.7",
    )

    assert cloudflare.sent[0]["remoteip"] == "203.0.113.7"


@pytest.mark.usefixtures("captcha_on")
async def test_token_from_another_form_is_rejected(cloudflare: type[_FakeClient]) -> None:
    """Токен, выданный под другое действие, для регистрации не годится."""
    cloudflare.payload = {"success": True, "action": "newsletter", "hostname": "shakhbanov.org"}

    with pytest.raises(turnstile.CaptchaError) as failure:
        await turnstile.verify("widget-token", action=turnstile.ACTION_AUTH)

    assert failure.value.code == "captcha_action_mismatch"


@pytest.mark.usefixtures("captcha_on")
async def test_token_from_another_site_is_rejected(
    cloudflare: type[_FakeClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Домен из вердикта сверяется со списком: чужая страница не проходит."""
    monkeypatch.setattr(settings, "turnstile_hostnames", ["shakhbanov.org"])
    cloudflare.payload = {"success": True, "action": "auth", "hostname": "phish.example"}

    with pytest.raises(turnstile.CaptchaError) as failure:
        await turnstile.verify("widget-token", action=turnstile.ACTION_AUTH)

    assert failure.value.code == "captcha_hostname_mismatch"


@pytest.mark.usefixtures("captcha_on")
async def test_configured_hostname_passes(
    cloudflare: type[_FakeClient],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "turnstile_hostnames", ["shakhbanov.org"])

    await turnstile.verify("widget-token", action=turnstile.ACTION_AUTH)

    assert cloudflare.sent[0]["response"] == "widget-token"
