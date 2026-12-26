"""Синтез речи: обращение к провайдеру и разбор его ответа.

Синтез идёт пофразно, а не абзацами и не статьёй целиком, и это решение
определяет всю остальную систему. Ответ на фразу — это ровно её звук, и его
длительность известна точно, без выравнивания расшифровки по словам и без
попыток угадать, где внутри длинного куска кончилось предложение. Метки
получаются арифметикой, а не измерением, и потому не расходятся никогда.

Провайдер отделён протоколом не ради красоты. Голос — самая заметная часть
озвучки и самая вероятная к замене: модели речи меняются чаще, чем модели
текста, а привязка к одной из них расползлась бы по сборке, аудиту и командам.
Здесь от провайдера требуется ровно одно — вернуть отсчёты на одну фразу.

Обращение идёт к `/audio/speech`, а не к `/chat/completions`: у моделей речи
свой эндпоинт, и разговорный на них отвечает отказом прямым текстом. Разница
не только в адресе. Разговорная модель понимает присланный текст как реплику
и отвечает на неё — на фразу «Есть книги, которые цитируют чаще, чем читают»
она рассуждает о книгах вместо того, чтобы её прочитать. Синтезатор читает.

Зерно генерации сознательно не передаётся, хотя модель его принимает. Ответ на
одну и ту же фразу обязан быть разным от попытки к попытке: аудит, найдя
проглоченное слово, переозвучивает кусок, и с закреплённым зерном он получал бы
ровно ту же испорченную запись — сколько бы раз ни просил.

Отдельно стоит запомнить: в общем списке моделей провайдера синтезаторов нет.
`/api/v1/models` их не перечисляет — ни одной с речью на выходе, — хотя они
работают. Проверять доступность модели по этому списку бессмысленно.
"""

import asyncio
import re
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final, Protocol

import httpx

from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.features.audio.audio_io import SAMPLE_RATE, pcm_from_reply

log = get_logger(__name__)

#: Фраза озвучивается секундами; минута с запасом покрывает и самую длинную.
REQUEST_TIMEOUT: Final = httpx.Timeout(90.0, connect=10.0, read=75.0)
_TRANSIENT: Final = "tts_busy"
_TOO_MANY = 429
_SERVER_ERROR = 500
#: Голые отсчёты, а не контейнер: разбирать нечего, а длина ответа вдвое
#: меньше, чем у того же в base64 внутри JSON.
_FORMAT: Final = "pcm"
#: Чем считать формат, если провайдер не объявил его ничем.
_FALLBACK_MIME: Final = ";".join(("audio/pcm", f"rate={SAMPLE_RATE}", "channels=1"))
#: Сколько знаков отказа попадает в журнал: причина умещается в первую строку.
_ERROR_TAIL: Final = 300
_TAG_RE: Final = re.compile(r"<[^>]{1,80}>")


class SpeechUnavailableError(DomainError):
    """Синтезатор недоступен или отказал."""

    status_code = 503
    code = "tts_unavailable"


@dataclass(frozen=True, slots=True)
class Clip:
    """Звук одной фразы: отсчёты и то, чем они получены."""

    pcm: bytes
    model: str
    voice: str


class SpeechProvider(Protocol):
    """Всё, что требуется от синтезатора."""

    @property
    def model(self) -> str:
        """Имя модели — попадает в отпечаток куска и в запись о дорожке."""

    @property
    def voice(self) -> str:
        """Имя голоса."""

    async def speak(self, text: str) -> Clip:
        """Озвучивает одну фразу."""


def _transient(exc: Exception) -> bool:
    """Имеет ли смысл вторая попытка.

    Повторяется только то, что меняется само: предел частоты, сбой на стороне
    провайдера, оборванное соединение. Отказ по ключу, по неизвестной модели
    или по несуществующему голосу повторять незачем — ответ будет тот же, а
    ожидание утроится.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return status == _TOO_MANY or status >= _SERVER_ERROR
    return isinstance(exc, httpx.TransportError)


def _pause(attempt: int) -> float:
    """Отступ перед следующей попыткой: экспонента с разбросом под потолком.

    Разброс обязателен. Озвучка идёт десятками одновременных запросов, и без
    него все они, упёршись в один предел частоты, вернутся к провайдеру
    одновременно и упрутся снова.
    """
    step: float = settings.audio_retry_base_seconds * (2**attempt)
    capped = min(step, settings.audio_retry_max_seconds)
    half = capped / 2
    return half + half * (secrets.randbelow(1000) / 1000)


async def _with_retries[T](attempt_call: Callable[[], Awaitable[T]]) -> T:
    """Выполняет обращение к провайдеру, повторяя временные сбои."""
    for attempt in range(settings.audio_retry_attempts):
        try:
            return await attempt_call()
        except SpeechUnavailableError as exc:
            last = attempt == settings.audio_retry_attempts - 1
            if exc.code != _TRANSIENT or last:
                raise
            delay = _pause(attempt)
            log.info("tts_retry", attempt=attempt + 1, pause=round(delay, 2))
            await asyncio.sleep(delay)
    raise SpeechUnavailableError("Синтезатор не ответил")


class OpenRouterSpeech:
    """Синтез речи через OpenRouter.

    Через тот же шлюз, что и остальные модели проекта, и тем же ключом: у
    провайдера есть отдельный эндпоинт синтеза, совместимый с OpenAI, и модели
    речи живут за ним.
    """

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    @property
    def model(self) -> str:
        """Модель синтеза из настроек."""
        return settings.audio_tts_model

    @property
    def voice(self) -> str:
        """Голос из настроек."""
        return settings.audio_voice

    def _spoken(self, text: str) -> str:
        """Что уезжает синтезатору.

        Указание о манере чтения идёт тем же полем, что и сама фраза: другого
        способа передать его у модели речи нет. Пустое указание не добавляется
        вовсе — лишняя строка перед фразой рискует быть прочитанной вслух.
        """
        style = settings.audio_style_prompt.strip()
        return f"{style}\n{text}" if style else text

    async def speak(self, text: str) -> Clip:
        """Озвучивает фразу, повторяя временные отказы провайдера."""
        return await _with_retries(lambda: self._once(text))

    async def _once(self, text: str) -> Clip:
        """Одно обращение к провайдеру без повторов."""
        key = settings.openrouter_api_key
        if key is None:
            raise SpeechUnavailableError(
                "Ключ OpenRouter не настроен",
                code="tts_not_configured",
            )

        client = self._client or _shared_client()
        try:
            response = await client.post(
                f"{settings.openrouter_base_url}/audio/speech",
                json={
                    "model": self.model,
                    "input": self._spoken(text),
                    "voice": self.voice,
                    "response_format": _FORMAT,
                },
                headers={
                    "Authorization": f"Bearer {key.get_secret_value()}",
                    "HTTP-Referer": settings.site_url,
                    "X-Title": settings.project_name,
                },
            )
            response.raise_for_status()
            payload = response.content
            mime = response.headers.get("content-type") or _FALLBACK_MIME
        except httpx.HTTPError as exc:
            log.warning("tts_request_failed", error=str(exc), detail=_reason(exc))
            code = _TRANSIENT if _transient(exc) else SpeechUnavailableError.code
            raise SpeechUnavailableError(f"Синтезатор недоступен: {exc}", code=code) from exc

        if not payload:
            raise SpeechUnavailableError("Синтезатор вернул пустой ответ")
        return Clip(pcm=pcm_from_reply(payload, mime), model=self.model, voice=self.voice)


def _reason(exc: httpx.HTTPError) -> str:
    """Причина отказа из тела ответа.

    Без неё в журнале остаётся голое «400», по которому не отличить
    неизвестную модель от несуществующего голоса и от неподдерживаемого
    формата — а это три разные правки в настройках.
    """
    if not isinstance(exc, httpx.HTTPStatusError):
        return ""
    # Тело у отказа текстовое, но у прокси перед провайдером бывает и
    # страницей: теги из неё в журнале не нужны.
    return _TAG_RE.sub(" ", exc.response.text)[:_ERROR_TAIL]


_client_singleton: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    """Общий HTTP-клиент: озвучка идёт сотнями запросов подряд.

    Свой клиент на фразу означал бы рукопожатие TLS на каждое предложение —
    на длинном руководстве это сотни лишних рукопожатий и минуты ожидания.
    """
    global _client_singleton  # noqa: PLW0603 — один клиент на процесс
    if _client_singleton is None or _client_singleton.is_closed:
        _client_singleton = httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            limits=httpx.Limits(max_connections=max(4, settings.audio_concurrency * 2)),
        )
    return _client_singleton


async def close_speech_client() -> None:
    """Закрывает общий клиент при остановке процесса."""
    global _client_singleton  # noqa: PLW0603 — освобождаем общий клиент
    if _client_singleton is not None:
        await _client_singleton.aclose()
        _client_singleton = None


def build_provider() -> SpeechProvider:
    """Синтезатор под настройки."""
    return OpenRouterSpeech()
