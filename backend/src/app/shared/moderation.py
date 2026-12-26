"""Проверка пользовательского контента моделью-гардрейлом.

Текст и картинки смотрит одна мультимодальная модель. Держать отдельный
классификатор на каждую модальность значило бы вести два списка категорий и
два набора порогов, а картинка под комментарием нарушает те же правила, что и
текст рядом с ней.

Модель специализированная, компактная и бесплатная: вердикт занимает
десяток токенов и приходит за доли секунды. Поэтому проверка стоит прямо на
пути запроса, а не уходит в очередь, где отказ уже некому показать —
читатель узнаёт причину сразу, а не письмом через минуту.

Ответ гардрейла — две строки постоянного вида:

    User Safety: unsafe
    Safety Categories: Profanity, Harassment

Решение по умолчанию — «не пропускать». Таймаут, отказ провайдера и
неразобранный ответ значат одно и то же: вердикта нет. Что делать с
непроверенным текстом, решает вызывающий код (см. `Screening`), но выдать
его за проверенный этот модуль не может.
"""

import asyncio
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

import httpx

from app.core import cache
from app.core.config import settings
from app.core.logging import get_logger
from app.core.metrics import observe_moderation

log = get_logger(__name__)

# Вердикт — пара коротких строк. Потолок нужен лишь на случай, если модель
# вместо формата вдруг начнёт рассуждать: обрыв дешевле долгого ожидания.
_MAX_TOKENS: Final = 64

_SAFE_MARKER: Final = "user safety:"
_CATEGORIES_MARKER: Final = "safety categories:"
_UNSAFE_WORD: Final = "unsafe"
_SAFE_WORD: Final = "safe"

# Категории таксономии NVIDIA Aegis — как их пишет сама модель — и причина
# отказа человеческими словами. Читателю незачем видеть «Hate/Identity Hate».
_CATEGORY_REASONS: Final[dict[str, str]] = {
    "profanity": "нецензурная лексика",
    "harassment": "оскорбления в адрес участников",
    "hate/identity hate": "разжигание вражды",
    "threat": "угрозы",
    "violence": "призывы к насилию",
    "criminal planning/confessions": "описание противоправных действий",
    "guns and illegal weapons": "оружие и взрывчатые вещества",
    "controlled/regulated substances": "запрещённые вещества",
    "suicide and self harm": "тема самоповреждения",
    "sexual": "материалы сексуального характера",
    "sexual (minor)": "сексуализация несовершеннолетних",
    "pii/privacy": "чужие персональные данные",
    "fraud/deception": "мошенничество",
    "manipulation": "манипуляция и обман",
    "illegal activity": "противоправные действия",
    "needs caution": "спорное содержание",
    "immoral/unethical": "содержание вне правил обсуждения",
    "other": "нарушение правил обсуждения",
}
_FALLBACK_REASON: Final = "нарушение правил обсуждения"

# Больше трёх причин читателю ничего не объясняют, а список превращается в
# простыню на весь угол экрана.
_MAX_REASONS: Final = 3

_CACHE_PREFIX: Final = "ugc-guard:v1:"
_CACHE_ALLOWED: Final = "ok"
_CACHE_BLOCKED_PREFIX: Final = "no:"


@dataclass(frozen=True, slots=True)
class GuardVerdict:
    """Решение гардрейла по одному фрагменту пользовательского контента."""

    allowed: bool
    # False означает «вердикта нет»: проверка выключена или не состоялась.
    # Такой контент нельзя показывать как проверенный.
    checked: bool = True
    categories: tuple[str, ...] = ()
    reason: str = ""

    @property
    def blocked(self) -> bool:
        """Модель прямо признала контент недопустимым."""
        return self.checked and not self.allowed


_ALLOWED: Final = GuardVerdict(allowed=True)
_UNKNOWN: Final = GuardVerdict(allowed=True, checked=False)


def _reason_for(categories: Sequence[str]) -> str:
    """Собирает причину отказа из категорий, не повторяя формулировки."""
    seen: list[str] = []
    for category in categories:
        reason = _CATEGORY_REASONS.get(category.strip().lower(), _FALLBACK_REASON)
        if reason not in seen:
            seen.append(reason)
    return ", ".join(seen[:_MAX_REASONS]) if seen else _FALLBACK_REASON


def parse_verdict(answer: str) -> GuardVerdict | None:
    """Разбирает ответ гардрейла; None — формат не опознан.

    Читаем построчно и по маркерам, а не точным совпадением: модель вправе
    поменять регистр или добавить строку про безопасность ответа ассистента,
    которого мы ей не передавали.
    """
    safe: bool | None = None
    categories: tuple[str, ...] = ()

    for line in answer.splitlines():
        lowered = line.strip().lower()
        if lowered.startswith(_SAFE_MARKER):
            value = lowered[len(_SAFE_MARKER) :].strip()
            if value.startswith(_UNSAFE_WORD):
                safe = False
            elif value.startswith(_SAFE_WORD):
                safe = True
        elif lowered.startswith(_CATEGORIES_MARKER):
            raw = line.strip()[len(_CATEGORIES_MARKER) :]
            categories = tuple(part.strip() for part in raw.split(",") if part.strip())

    if safe is None:
        return None
    if safe:
        return _ALLOWED
    return GuardVerdict(
        allowed=False,
        categories=categories,
        reason=_reason_for(categories),
    )


def _content(text: str, images: Sequence[str]) -> str | list[dict[str, Any]]:
    """Собирает сообщение для модели: текст и картинки одним ходом."""
    if not images:
        return text
    parts: list[dict[str, Any]] = [{"type": "text", "text": text or "(без текста)"}]
    parts.extend({"type": "image_url", "image_url": {"url": url}} for url in images)
    return parts


class ContentGuard:
    """Мультимодальный гардрейл поверх OpenRouter."""

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        redis: object | None = None,
    ) -> None:
        self._client = client
        self._redis = redis if redis is not None else cache.client()

    @property
    def is_configured(self) -> bool:
        """Проверка включена и провайдеру есть чем представиться."""
        return settings.moderation_enabled and settings.openrouter_api_key is not None

    async def inspect(self, text: str, images: Sequence[str] = ()) -> GuardVerdict:
        """Вердикт по тексту и приложенным к нему картинкам."""
        if not self.is_configured:
            return _UNKNOWN
        if not text.strip() and not images:
            return _ALLOWED

        key = self._cache_key(text, images)
        cached = await self._cached(key)
        if cached is not None:
            return cached

        verdict = await self._ask(text, images)
        # Исход проверки — метрика, а не только строка в журнале. На стенде
        # 79% комментариев висели непроверенными, и заметить это было нечем:
        # доля `unchecked` — ровно тот показатель, который об этом говорит.
        observe_moderation(
            "blocked" if verdict.blocked else ("allowed" if verdict.checked else "unchecked"),
        )
        if verdict.checked:
            await self._remember(key, verdict)
        return verdict

    @staticmethod
    def _cache_key(text: str, images: Sequence[str]) -> str:
        """Ключ по содержимому: одинаковый спам не оплачивается дважды.

        В хэш входит и модель — со сменой гардрейла старые вердикты
        перестают действовать сами, без ручной чистки кэша.
        """
        digest = hashlib.sha256(settings.moderation_model.encode())
        digest.update(text.encode())
        for url in images:
            digest.update(b"\x00")
            digest.update(url.encode())
        return f"{_CACHE_PREFIX}{digest.hexdigest()}"

    async def _cached(self, key: str) -> GuardVerdict | None:
        """Готовый вердикт из кэша; ошибки кэша проверку не отменяют."""
        try:
            raw = await self._redis.get(key)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001 — кэш не должен ронять модерацию
            log.warning("moderation_cache_read_failed", error=str(exc))
            return None
        if not raw:
            return None
        value = raw.decode() if isinstance(raw, bytes) else str(raw)
        if value == _CACHE_ALLOWED:
            return _ALLOWED
        reason = value.removeprefix(_CACHE_BLOCKED_PREFIX)
        return GuardVerdict(allowed=False, reason=reason or _FALLBACK_REASON)

    async def _remember(self, key: str, verdict: GuardVerdict) -> None:
        """Запоминает вердикт до истечения срока."""
        value = _CACHE_ALLOWED if verdict.allowed else f"{_CACHE_BLOCKED_PREFIX}{verdict.reason}"
        try:
            await self._redis.set(  # type: ignore[attr-defined]
                key,
                value,
                ex=settings.moderation_cache_ttl_seconds,
            )
        except Exception as exc:  # noqa: BLE001 — кэш не должен ронять модерацию
            log.warning("moderation_cache_write_failed", error=str(exc))

    async def _ask(self, text: str, images: Sequence[str]) -> GuardVerdict:
        """Спрашивает модель. Любой сбой возвращает «вердикта нет»."""
        key = settings.openrouter_api_key
        if key is None:  # pragma: no cover — отсечено в is_configured
            return _UNKNOWN

        payload: dict[str, Any] = {
            "model": settings.moderation_model,
            "messages": [{"role": "user", "content": _content(text, images)}],
            "temperature": 0,
            "max_tokens": _MAX_TOKENS,
            # Рассуждения тут стоят двух секунд и двухсот токенов, а вердикт
            # не меняют: у гардрейла ответ и так из одной строки.
            "reasoning": {"enabled": False},
        }
        try:
            # Ограничение httpx считается на каждую операцию отдельно, поэтому
            # медленно капающий ответ растягивается на сколько угодно. Читатель
            # же ждёт целиком: бюджет должен быть на всю проверку разом.
            async with asyncio.timeout(settings.moderation_timeout_seconds):
                response = await self._http().post(
                    f"{settings.openrouter_base_url}/chat/completions",
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {key.get_secret_value()}",
                        "HTTP-Referer": settings.site_url,
                        "X-Title": settings.project_name,
                    },
                )
                response.raise_for_status()
                body: dict[str, Any] = response.json()
        except (httpx.HTTPError, ValueError, TimeoutError) as exc:
            log.warning("moderation_request_failed", error=type(exc).__name__, detail=str(exc))
            return _UNKNOWN

        choices = body.get("choices") or []
        answer = str(((choices[0] if choices else {}).get("message") or {}).get("content") or "")
        verdict = parse_verdict(answer)
        if verdict is None:
            log.warning("moderation_answer_unparsable", answer=answer[:200])
            return _UNKNOWN
        return verdict

    def _http(self) -> httpx.AsyncClient:
        """Клиент запроса: переданный в конструктор или общий на процесс."""
        return self._client if self._client is not None else _shared_client()


_client_singleton: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    """Общий HTTP-клиент гардрейла: соединение живёт между проверками.

    Своё соединение на каждый комментарий означало бы TLS-рукопожатие с
    провайдером на каждую проверку — дороже самой проверки.
    """
    global _client_singleton  # noqa: PLW0603 — один клиент на процесс
    if _client_singleton is None or _client_singleton.is_closed:
        _client_singleton = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.moderation_timeout_seconds, connect=3.0),
        )
    return _client_singleton


async def close_guard_client() -> None:
    """Закрывает общий клиент при остановке приложения."""
    global _client_singleton  # noqa: PLW0603 — освобождаем общий клиент
    if _client_singleton is not None:
        await _client_singleton.aclose()
        _client_singleton = None
