"""Проверка токена Cloudflare Turnstile.

Виджет в браузере выдаёт одноразовый токен, а решение о том, человек это или
нет, принимает Cloudflare — здесь только обмен токена на вердикт. Токен
одноразовый и живёт около пяти минут, поэтому проверка выполняется ровно один
раз за запрос, до всякой работы с базой.

Мало убедиться, что вердикт успешный: Cloudflare возвращает ещё и действие,
под которым выдавался токен, и домен, где стоял виджет. Обе величины
сверяются — иначе токен, полученный на форме подписки или на чужой странице
с тем же site key, подошёл бы и для входа в аккаунт.
"""

from typing import Final

import httpx
from fastapi import status

from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import get_logger

log = get_logger(__name__)

# Действие, под которым виджет выдаёт токен. Оно одно на всю форму входа, а не
# по одному на эндпоинт: вкладки «Вход» и «Регистрация» — это один виджет на
# одной странице, и «Забыли пароль?» нажимают с любой из них. Действие говорит,
# что токен получен именно на форме входа, а не на другом виджете сайта с тем
# же site key, — этого и требует Cloudflare.
ACTION_AUTH: Final = "auth"
# Подписка на письмо и вопрос с сайта. Действия разные, потому что токен,
# полученный на одной форме, не должен подходить к другой.
ACTION_NEWSLETTER: Final = "newsletter"
ACTION_FEEDBACK: Final = "feedback"

# Ответ Cloudflare содержит машинные коды ошибок; эти два означают, что токен
# уже израсходован или просрочен — читателю нужно пройти проверку заново.
_RETRYABLE_CODES: Final = frozenset({"timeout-or-duplicate", "invalid-input-response"})


class CaptchaError(DomainError):
    """Проверка «я не робот» не пройдена."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "captcha_failed"


async def verify(
    token: str | None,
    *,
    action: str,
    remote_ip: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> None:
    """Подтверждает токен виджета или поднимает :class:`CaptchaError`."""
    secret = settings.turnstile_secret_key
    if secret is None:
        return

    if not token:
        raise CaptchaError("Подтвердите, что вы человек", code="captcha_required")

    payload = {"secret": secret.get_secret_value(), "response": token}
    if remote_ip:
        payload["remoteip"] = remote_ip

    http = client or _shared_client()
    try:
        response = await http.post(settings.turnstile_verify_url, data=payload)
        response.raise_for_status()
        body: dict[str, object] = response.json()
    except httpx.HTTPError as exc:
        # Cloudflare недоступен — это наша авария, а не вина читателя, но
        # пропускать запрос без проверки нельзя: так снимается вся защита.
        log.warning("turnstile_unavailable", error=type(exc).__name__)
        raise CaptchaError(
            "Проверка недоступна, попробуйте позже",
            code="captcha_unavailable",
        ) from exc

    if body.get("success") is not True:
        _raise_for_codes(body)

    _ensure_matches_request(body, action)


def _raise_for_codes(body: dict[str, object]) -> None:
    """Разбирает отказ Cloudflare и переводит его в ошибку для читателя."""
    raw_codes = body.get("error-codes")
    codes = [str(item) for item in raw_codes] if isinstance(raw_codes, list) else []
    log.info("turnstile_rejected", codes=codes)
    if any(code in _RETRYABLE_CODES for code in codes):
        raise CaptchaError("Проверка устарела, пройдите её заново", code="captcha_expired")
    raise CaptchaError("Проверка не пройдена", code="captcha_failed")


def _ensure_matches_request(body: dict[str, object], action: str) -> None:
    """Сверяет действие и домен: успешный вердикт сам по себе ничего не значит."""
    returned_action = body.get("action")
    if returned_action != action:
        log.warning("turnstile_action_mismatch", expected=action, received=returned_action)
        raise CaptchaError("Проверка не пройдена", code="captcha_action_mismatch")

    allowed = settings.turnstile_hostnames
    if not allowed:
        return
    hostname = body.get("hostname")
    if not isinstance(hostname, str) or hostname not in allowed:
        log.warning("turnstile_hostname_rejected", hostname=hostname)
        raise CaptchaError("Проверка не пройдена", code="captcha_hostname_mismatch")


_client_singleton: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    """Общий клиент проверки: соединение живёт между запросами.

    Раньше на каждую проверку создавался новый `AsyncClient`, то есть каждая
    попытка входа стоила полного рукопожатия TLS с Cloudflare. Присланный
    мусорный токен обходился нам дороже, чем нападающему: сама антибот-защита
    работала усилителем. Рядом, в гардрейле контента, ровно эта задача решена
    общим клиентом — здесь то же решение.
    """
    global _client_singleton  # noqa: PLW0603 — один клиент на процесс
    if _client_singleton is None or _client_singleton.is_closed:
        _client_singleton = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.turnstile_timeout_seconds, connect=3.0),
        )
    return _client_singleton


async def close_client() -> None:
    """Закрывает общий клиент при остановке приложения."""
    global _client_singleton  # noqa: PLW0603 — освобождаем общий клиент
    if _client_singleton is not None:
        await _client_singleton.aclose()
        _client_singleton = None
