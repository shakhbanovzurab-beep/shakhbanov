"""Клиент OpenRouter: вызовы модели и подсчёт стоимости."""

import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.features.leo.completion import (
    Completion,
    Final,
    ReasoningDelta,
    StreamChunk,
    TextDelta,
    ToolInvocation,
)
from app.features.leo.llm_wire import ToolCallDraft, absorb_chunk, parse_arguments, sse_data

log = get_logger(__name__)

REQUEST_TIMEOUT_SECONDS = 90.0

# В потоковом режиме важно не общее время ответа, а пауза между кусками:
# ответ целиком может идти долго, но молчание дольше минуты — это обрыв.
STREAM_TIMEOUT = httpx.Timeout(REQUEST_TIMEOUT_SECONDS, connect=10.0, read=60.0)


class LLMUnavailableError(DomainError):
    """Провайдер недоступен или вернул ошибку."""

    status_code = 503
    code = "llm_unavailable"


# Код временного сбоя: 429 и 5xx провайдера, оборванное соединение. Отличается
# от прочих отказов тем, что вторая попытка имеет смысл, — а 400 и 401 сколько
# ни повторяй, ответ будет тот же.
TRANSIENT = "llm_busy"


def _transient(exc: Exception) -> bool:
    """Стоит ли пробовать ещё раз.

    Повторяются только временные сбои. Отказ по ключу, по формату запроса или
    по неизвестной модели повторять незачем: провайдер ответит так же, а
    читатель прождёт втрое дольше.
    """
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        busy = status == httpx.codes.TOO_MANY_REQUESTS
        return busy or status >= httpx.codes.INTERNAL_SERVER_ERROR
    # Оборванное соединение, таймаут чтения, недоступный хост: до провайдера не
    # дошло или ответ не доехал — второй заход законен.
    return isinstance(exc, httpx.TransportError)


def _pause(attempt: int) -> float:
    """Сколько ждать перед следующей попыткой.

    Экспонента с разбросом и потолком. Разброс обязателен: без него все
    реплики API, упёршиеся в один и тот же предел частоты, вернутся к
    провайдеру одновременно и упрутся в него снова.

    Разброс идёт внутрь потолка, а не поверх него: множитель вокруг единицы
    выносил бы ожидание за предел в полтора раза — предел, который для того и
    поставлен, чтобы читатель не ждал дольше положенного. Половина отступа
    фиксирована, половина случайна: так и не сходится, и не вырождается в ноль.
    """
    step: float = settings.leo_retry_base_seconds * (2**attempt)
    capped = min(step, settings.leo_retry_max_seconds)
    half = capped / 2
    return half + half * (secrets.randbelow(1000) / 1000)


class OpenRouterClient:
    """Тонкая обёртка над OpenRouter Chat Completions."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    def _http(self) -> tuple[httpx.AsyncClient, bool]:
        """Клиент для запроса и признак «его нужно закрыть после».

        Свой клиент на каждый вызов означал бы новое TLS-рукопожатие с
        провайдером на каждое сообщение. Общий клиент держит соединение
        открытым; переданный извне (тесты) закрывать не наше дело.
        """
        if self._client is not None:
            return self._client, False
        return _shared_client(), False

    @staticmethod
    def _headers() -> dict[str, str]:
        """Заголовки запроса к провайдеру."""
        key = settings.openrouter_api_key
        if key is None:
            raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")
        return {
            "Authorization": f"Bearer {key.get_secret_value()}",
            "HTTP-Referer": settings.site_url,
            "X-Title": settings.project_name,
        }

    async def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Выполняет запрос к провайдеру и разбирает ответ."""
        if settings.openrouter_api_key is None:
            raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")

        client, owned = self._http()
        try:
            response = await client.post(
                f"{settings.openrouter_base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
            )
            response.raise_for_status()
            body: dict[str, Any] = response.json()
        except httpx.HTTPError as exc:
            log.warning("llm_request_failed", error=str(exc))
            raise LLMUnavailableError("Leo сейчас недоступен, попробуйте позже") from exc
        finally:
            if owned:
                await client.aclose()
        return body

    @staticmethod
    def _payload(
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        model: str | None,
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Полезная нагрузка запроса: у обычного и потокового вызова общая."""
        payload: dict[str, Any] = {
            "model": model or settings.leo_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "usage": {"include": True},
        }
        if tools:
            payload["tools"] = tools
            # auto: модель сама решает, нужен ли инструмент. Вопрос не про блог
            # незачем сопровождать поиском по блогу.
            payload["tool_choice"] = "auto"

        # Без этого рассуждающая модель молчит несколько секунд, пока думает.
        reasoning = _reasoning_option()
        if reasoning is not None:
            payload["reasoning"] = reasoning
        return payload

    async def stream(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> AsyncIterator[StreamChunk]:
        """Один ход модели, отдаваемый по мере генерации.

        Текст уходит кусками сразу, поэтому читатель видит ответ с первых
        токенов. Последним приходит `Final` — там собранные вызовы
        инструментов и расход, которые до конца потока неизвестны.
        """
        if settings.openrouter_api_key is None:
            raise LLMUnavailableError("Ключ OpenRouter не настроен", code="llm_not_configured")

        payload = self._payload(messages, tools, model, temperature, max_tokens)
        payload["stream"] = True

        client, owned = self._http()
        try:
            async for chunk in self._attempts(client, payload):
                yield chunk
        finally:
            if owned:
                await client.aclose()

    async def _attempts(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
    ) -> AsyncIterator[StreamChunk]:
        """Повторяет ход, пока это безопасно.

        Безопасно — пока наружу не ушло ни куска. Ход, начавший отдавать текст
        или собравший вызовы инструментов, вслепую не переигрывается: читатель
        увидел бы ответ дважды, а инструмент мог бы выполниться дважды. §11
        требует именно этого: сначала проверить, не выполнилось ли уже.

        Дальше первого куска повтора нет вовсе — и это не упущение. Заново
        просить модель посреди ответа значит начать другой ответ, а не
        продолжить прежний.
        """
        for attempt in range(settings.leo_retry_attempts):
            delivered = False
            try:
                async for chunk in self._read_stream(client, payload):
                    delivered = True
                    yield chunk
            except LLMUnavailableError as exc:
                last = attempt == settings.leo_retry_attempts - 1
                if delivered or exc.code != TRANSIENT or last:
                    raise
                pause = _pause(attempt)
                log.info("llm_retry", attempt=attempt + 1, pause=round(pause, 2))
                await asyncio.sleep(pause)
                continue
            return

    async def _read_stream(
        self,
        client: httpx.AsyncClient,
        payload: dict[str, Any],
    ) -> AsyncIterator[StreamChunk]:
        """Читает SSE провайдера и собирает из кусков законченный ход."""
        text_parts: list[str] = []
        drafts: dict[int, ToolCallDraft] = {}
        usage: dict[str, Any] = {}
        finish_reason: str | None = None
        model_name = str(payload["model"])

        try:
            async with client.stream(
                "POST",
                f"{settings.openrouter_base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
            ) as response:
                if response.status_code >= httpx.codes.BAD_REQUEST:
                    await response.aread()
                    # Причина отказа приходит телом. Без неё в логе остаётся
                    # голое «400», по которому ничего не понять.
                    log.warning(
                        "llm_stream_rejected",
                        status=response.status_code,
                        body=response.text[:500],
                    )
                    response.raise_for_status()

                async for event in response.aiter_lines():
                    data = sse_data(event)
                    if data is None:
                        continue
                    if data == "[DONE]":
                        break

                    body = json.loads(data)
                    model_name = str(body.get("model") or model_name)
                    usage = body.get("usage") or usage
                    delta_text, reasoning, finish = absorb_chunk(body, drafts)
                    finish_reason = finish or finish_reason
                    if reasoning:
                        yield ReasoningDelta(text=reasoning)
                    if delta_text:
                        text_parts.append(delta_text)
                        yield TextDelta(text=delta_text)
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            log.warning("llm_stream_failed", error=str(exc))
            code = TRANSIENT if _transient(exc) else LLMUnavailableError.code
            raise LLMUnavailableError("Leo сейчас недоступен, попробуйте позже", code=code) from exc

        yield Final(
            completion=Completion(
                content="".join(text_parts),
                tool_calls=[draft.build() for _, draft in sorted(drafts.items()) if draft.name],
                prompt_tokens=int(usage.get("prompt_tokens", 0)),
                completion_tokens=int(usage.get("completion_tokens", 0)),
                cost_usd=float(usage.get("cost", 0.0)),
                finish_reason=finish_reason,
                model=model_name,
            ),
        )

    async def complete(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> Completion:
        """Один вызов модели; может вернуть запрос на инструменты."""
        payload = self._payload(messages, tools, model, temperature, max_tokens)
        body = await self._post(payload)
        choices = body.get("choices") or []
        if not choices:
            raise LLMUnavailableError("Провайдер вернул пустой ответ")

        choice = choices[0]
        message = choice.get("message") or {}
        usage = body.get("usage") or {}

        return Completion(
            content=str(message.get("content") or ""),
            tool_calls=[
                ToolInvocation(
                    call_id=str(call.get("id", "")),
                    name=str((call.get("function") or {}).get("name", "")),
                    arguments=parse_arguments((call.get("function") or {}).get("arguments")),
                )
                for call in (message.get("tool_calls") or [])
            ],
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            cost_usd=float(usage.get("cost", 0.0)),
            finish_reason=choice.get("finish_reason"),
            model=str(body.get("model") or payload["model"]),
        )


_client_singleton: httpx.AsyncClient | None = None


def _shared_client() -> httpx.AsyncClient:
    """Общий HTTP-клиент к провайдеру: держит соединение между запросами."""
    global _client_singleton  # noqa: PLW0603 — один клиент на процесс
    if _client_singleton is None or _client_singleton.is_closed:
        _client_singleton = httpx.AsyncClient(timeout=STREAM_TIMEOUT)
    return _client_singleton


async def close_llm_client() -> None:
    """Закрывает общий клиент при остановке приложения."""
    global _client_singleton  # noqa: PLW0603 — освобождаем общий клиент
    if _client_singleton is not None:
        await _client_singleton.aclose()
        _client_singleton = None


def _reasoning_option() -> dict[str, Any] | None:
    """Настройка размышлений в формате провайдера; None — не передавать вовсе."""
    if settings.leo_reasoning == "default":
        return None
    if settings.leo_reasoning == "off":
        return {"enabled": False}
    return {"effort": settings.leo_reasoning}
