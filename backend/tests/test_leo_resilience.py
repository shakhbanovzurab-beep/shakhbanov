"""Повторы и таймауты: что делать, когда провайдер занят, а инструмент завис.

§11 требует двух разных вещей, и обе про меру.

Повторы — «только для временных сбоев, с экспоненциальной задержкой и
джиттером, с потолком». Повторять отказ по ключу или по формату запроса
бессмысленно: провайдер ответит так же, а читатель прождёт втрое дольше.
И отдельно: «мутирующее действие вслепую не повторяется — сначала проверяется,
не выполнилось ли оно». Здесь это значит: ход, уже отдавший наружу хоть кусок,
не переигрывается. Иначе читатель увидел бы ответ дважды, а вызов инструмента
мог бы выполниться дважды.

Таймауты — «на каждом уровне: узел, инструмент, запуск, задача целиком». Смысл
не в том, чтобы оборвать работу, а в том, чтобы зависший вызов не забрал с
собой всё, что агент успел сделать.
"""

import asyncio
from typing import Any, ClassVar

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.leo.completion import TextDelta
from app.features.leo.graph.nodes.execute import run_tool
from app.features.leo.graph.state import ToolRequest
from app.features.leo.i18n import Phrase
from app.features.leo.llm import LLMUnavailableError, OpenRouterClient, _pause, _transient
from app.features.leo.models import Conversation
from app.features.leo.tools import Tool, ToolResult
from app.shared.enums import Locale
from tests.leo_harness import context, conversation, runtime  # noqa: F401


def rejected(status: int) -> httpx.HTTPStatusError:
    """Отказ провайдера с этим кодом."""
    request = httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions")
    return httpx.HTTPStatusError(
        "отказ",
        request=request,
        response=httpx.Response(status, request=request),
    )


# --- Что стоит повторять ---


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_a_busy_provider_is_worth_another_try(status: int) -> None:
    """Занятая очередь и сбой на той стороне проходят со второй попытки."""
    assert _transient(rejected(status)) is True


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_a_rejected_request_is_not_worth_repeating(status: int) -> None:
    """Ключ, формат и неизвестная модель от повтора не исправятся.

    Повторять такое — значит утроить ожидание читателя ради того же ответа.
    """
    assert _transient(rejected(status)) is False


def test_a_broken_connection_is_transient() -> None:
    """До провайдера не дошло или ответ не доехал — второй заход законен."""
    request = httpx.Request("POST", "https://openrouter.ai/")

    assert _transient(httpx.ConnectError("нет связи", request=request)) is True
    assert _transient(httpx.ReadTimeout("молчит", request=request)) is True


def test_a_broken_answer_is_not_transient() -> None:
    """Неразобранный ответ — это не занятость, и повтор его не починит."""
    assert _transient(ValueError("не json")) is False


# --- Отступ между попытками ---


def test_the_pause_grows_and_never_exceeds_its_ceiling() -> None:
    """Экспонента с потолком: без него четвёртая попытка ждала бы дольше хода."""
    for attempt in range(6):
        assert 0 < _pause(attempt) <= settings.leo_retry_max_seconds


def test_the_pause_is_scattered() -> None:
    """Разброс обязателен.

    Без него все реплики API, упёршиеся в один предел частоты, вернутся к
    провайдеру одновременно — и упрутся в него снова.
    """
    pauses = {_pause(3) for _ in range(20)}

    assert len(pauses) > 1


# --- Повтор не переигрывает сделанное ---


def sse(text: str) -> httpx.Response:
    """Ответ провайдера потоком: один кусок текста и конец."""
    body = ('data: {"model":"m","choices":[{"delta":{"content":"%s"}}]}\n\ndata: [DONE]\n\n') % text
    return httpx.Response(200, text=body)


class Provider:
    """Поддельный провайдер: отвечает заготовленным по очереди.

    Подменяется транспорт, а не метод клиента: так проверяется настоящий путь
    — `stream` вызывает повторы, повторы читают поток, поток идёт по HTTP.
    Подмени я приватный метод, тест прошёл бы и в том случае, если бы повторы
    не звались вовсе.
    """

    def __init__(self, *answers: httpx.Response) -> None:
        self.answers = list(answers)
        self.calls = 0

    def transport(self) -> httpx.MockTransport:
        """Транспорт, который считает обращения и отдаёт заготовленное."""

        def handle(request: httpx.Request) -> httpx.Response:
            del request
            self.calls += 1
            return self.answers.pop(0) if self.answers else sse("последний")

        return httpx.MockTransport(handle)


async def talking(provider: Provider) -> OpenRouterClient:
    """Клиент модели, разговаривающий с этим провайдером."""
    return OpenRouterClient(client=httpx.AsyncClient(transport=provider.transport()))


async def spoken(client: OpenRouterClient) -> list[str]:
    """Текст, доехавший до читателя."""
    return [
        chunk.text
        async for chunk in client.stream([{"role": "user", "content": "?"}])
        if isinstance(chunk, TextDelta)
    ]


@pytest.fixture
def provider_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ на месте, а паузы между попытками нулевые.

    Не autouse: арифметику отступа проверяют настоящие настройки, и обнулить
    их для всего набора значило бы проверять ноль вместо экспоненты.
    """
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))
    monkeypatch.setattr(settings, "leo_retry_base_seconds", 0.0)
    monkeypatch.setattr(settings, "leo_retry_max_seconds", 0.0)


async def test_a_busy_provider_is_asked_again(provider_ready: None) -> None:
    """Временный отказ не доезжает до читателя, если вторая попытка удалась."""
    del provider_ready
    provider = Provider(httpx.Response(429), sse("готово"))

    said = await spoken(await talking(provider))

    assert said == ["готово"]
    assert provider.calls == 2


async def test_a_rejected_request_is_not_asked_again(provider_ready: None) -> None:
    """Отказ по ключу или формату повтор не исправит."""
    del provider_ready
    provider = Provider(httpx.Response(401), sse("готово"))

    with pytest.raises(LLMUnavailableError):
        await spoken(await talking(provider))

    assert provider.calls == 1


async def test_attempts_run_out(provider_ready: None) -> None:
    """Повторять бесконечно нельзя: читатель ждёт ответа, а не упорства."""
    del provider_ready
    provider = Provider(*[httpx.Response(503) for _ in range(10)])

    with pytest.raises(LLMUnavailableError):
        await spoken(await talking(provider))

    assert provider.calls == settings.leo_retry_attempts


async def test_a_turn_that_already_spoke_is_not_replayed(provider_ready: None) -> None:
    """Начатый ответ вслепую не переигрывается (§11).

    Поток оборвался, успев отдать половину. Вторая попытка начала бы другой
    ответ, а не продолжила прежний, — и вызовы инструментов, собранные до
    обрыва, выполнились бы дважды.
    """
    broken = httpx.Response(
        200,
        text='data: {"model":"m","choices":[{"delta":{"content":"половина"}}]}\n\nda',
    )
    del provider_ready
    provider = Provider(broken, sse("вторая жизнь"))

    said = [
        chunk.text
        async for chunk in (await talking(provider)).stream([{"role": "user", "content": "?"}])
        if isinstance(chunk, TextDelta)
    ]

    # Оборванный поток договорил тем, что успел: повтора не было.
    assert said == ["половина"]
    assert provider.calls == 1


# --- Таймаут инструмента ---


class Slow(Tool):
    """Инструмент, который не отвечает никогда."""

    name = "slow_tool"
    running_label = Phrase("Думаю…", "Thinking…")
    description = Phrase("Не отвечает", "Does not answer")
    parameters: ClassVar[dict[str, Any]] = {"type": "object", "properties": {}}
    timeout_seconds: ClassVar[float] = 0.05

    def __init__(self) -> None:
        super().__init__(Locale.RU)

    async def run(self, session: AsyncSession, arguments: dict[str, Any]) -> ToolResult:
        """Зависает."""
        del session, arguments
        await asyncio.sleep(60)
        return ToolResult("не дождётесь", "не дождётесь", [])


async def test_a_hanging_tool_does_not_take_the_turn_with_it(
    session: AsyncSession,
    conversation: Conversation,  # noqa: F811
) -> None:
    """Зависший вызов кончается шагом с ошибкой, а не молчанием.

    У хода свой бюджет времени, и упереться в него из-за одного вызова значит
    потерять всё, что агент успел сделать до него.
    """
    ctx = context(session, conversation, toolbox={"slow_tool": Slow()})
    call = ToolRequest(call_id="1", name="slow_tool", arguments={})

    content, step, citations = await run_tool(ctx, call)

    assert step.is_error is True
    assert "не дождался" in step.label
    assert "не ответил" in content
    assert citations == []


def test_every_tool_carries_its_own_ceiling() -> None:
    """§5: у каждого инструмента свой таймаут, а не общий на всех."""
    assert Slow.timeout_seconds == 0.05
    assert Tool.timeout_seconds == settings.leo_tool_seconds
