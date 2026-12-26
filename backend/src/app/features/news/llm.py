"""Обращение к модели со строгой схемой ответа.

Свой клиент, а не общий с агентом Leo, потому что разговоры разные. У Leo —
диалог с инструментами и потоковой выдачей; здесь — один вопрос, один ответ по
схеме, ноль инструментов и ноль доступа к сети. Смешав их, пришлось бы носить
в новостной конвейер то, чего ему нельзя.

Ответ разбирается Pydantic и ничем иным. Свободный текст — это отказ шага, а
не результат: модель, которая «почти ответила», в новостях хуже модели,
которая не ответила, — второе видно, первое нет.
"""

import json
from typing import Any, Final

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.logging import get_logger
from app.features.news.prompts import GUARD, leaked

log = get_logger(__name__)

#: Ждём ответа не дольше этого. Триаж — шаг конвейера, а не диалог: зависший
#: запрос держит прогон, а не человека.
TIMEOUT: Final = httpx.Timeout(60.0, connect=10.0)

#: Сколько раз повторяем ответ, не прошедший схему. Один: модель, не
#: справившаяся дважды, не справится и на третий, а платить за это незачем.
RETRIES: Final = 1

#: Температура ноль. Нам нужен разбор, а не сочинение: одинаковый вход обязан
#: давать одинаковый ответ, иначе решения перестают быть воспроизводимыми.
TEMPERATURE: Final = 0.0


#: Ответ провайдера на попытку отключить рассуждение у модели, которая без
#: него не работает. Ловится по тексту, потому что кода у этого случая нет.
_THINKING_REQUIRED: Final = "reasoning is mandatory"

#: Чем заменяется отключённое рассуждение у модели, которая без него не
#: работает. **Не отсутствием поля.** Первая редакция снимала `reasoning`
#: целиком, и модель начинала думать с настройками по умолчанию — а думает она
#: в тот же бюджет ответа. На живом прогоне проверяющий обрывался на шестистах
#: знаках посреди строки JSON, и статья получала «ноль утверждений» вместо
#: разбора: приговор выглядел как отсутствие фактов, хотя факты были.
_LEAST_THINKING: Final[dict[str, object]] = {"effort": "low"}

#: Запас бюджета на само рассуждение. Видимый ответ обязан уместиться целиком
#: после того, как модель подумала, поэтому запас добавляется к запрошенному
#: пределу, а не отнимается от него.
_THINKING_HEADROOM: Final = 4_000


class ModelRefusedError(Exception):
    """Модель не дала разбираемого ответа.

    Отдельный вид ошибки: сетевой сбой повторяют, а отказ разбора означает,
    что шаг для этого материала не выполнен, и дальше его вести нельзя.
    """


def _strict(node: dict[str, Any]) -> None:
    """Делает объект схемы строгим по правилам структурного вывода.

    Два требования, и оба не формальность. Лишние поля запрещены: без этого
    модель дописывает в ответ пояснения, а разбор их молча проглатывает.
    Обязательны все поля до единого: провайдер, видя поле необязательным,
    просто его не выводит — и `actors` пропадал из ответа, хотя в схеме был.
    Необязательность выражается допустимым null, а не отсутствием.
    """
    node["additionalProperties"] = False
    node["required"] = list(node.get("properties", {}))


def _schema_of(model: type[BaseModel]) -> dict[str, Any]:
    """Схема ответа в том виде, в каком её принимает провайдер."""
    schema = model.model_json_schema()
    _strict(schema)
    for definition in schema.get("$defs", {}).values():
        if definition.get("type") == "object":
            _strict(definition)
    return schema


#: Ошибки длины, к которым жалоба добавляет, сколько вышло: «не длиннее 200»
#: без числа модель не исправляет — знаки она считать не умеет.
_LENGTH_ERRORS: Final = frozenset({"string_too_long", "string_too_short"})


def _complaint(exc: ValidationError) -> str:
    """Что не так с ответом — поле, правило и, для длины, сколько вышло.

    Само значение в жалобу не попадает: оно уже лежит в ответе модели,
    который едет перед жалобой, и дублировать его незачем.
    """
    lines = []
    for error in exc.errors(include_url=False):
        place = ".".join(str(part) for part in error["loc"]) or "ответ"
        line = f"- {place}: {error['msg']}"
        value = error.get("input")
        if error["type"] in _LENGTH_ERRORS and isinstance(value, str):
            line += f" (сейчас {len(value)})"
        lines.append(line)
    return (
        "Ответ не прошёл схему. Исправь только эти поля, остальное оставь "
        "как было, и верни ответ целиком:\n" + "\n".join(lines)
    )


def _with_complaint(payload: dict[str, Any], raw: str, exc: ValidationError) -> dict[str, Any]:
    """Повтор, который знает, что было не так.

    Повтор того же запроса при нулевой температуре даёт тот же ответ: на живом
    прогоне автор дважды подряд написал лид длиннее 200 знаков, и событие,
    прошедшее отбор, осталось без статьи. Поэтому модель видит свой ответ и
    причину отказа. Свой ответ возвращается ей в роли assistant и только
    прошедший канарейку: до схемы ответ доходит после её проверки.
    """
    retry = dict(payload)
    retry["messages"] = [
        *payload["messages"],
        {"role": "assistant", "content": raw},
        {"role": "user", "content": _complaint(exc)},
    ]
    return retry


class Structured:
    """Один вопрос — один ответ по схеме."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client
        #: Во что обошлись вопросы этого клиента. Считается по ответу
        #: провайдера, а не по прикидке из токенов: цены меняются, а счёт
        #: приходит по факту.
        self.spent_usd: float = 0.0

    async def ask[T: BaseModel](
        self,
        *,
        schema: type[T],
        system: str,
        user: str,
        model: str | None = None,
        max_tokens: int = 2048,
        thinking: bool = False,
    ) -> T:
        """Задаёт вопрос и возвращает разобранный ответ.

        Ограда против внедрения инструкций приписывается к правилам здесь, а
        не в вызывающем коде: забыть её в одном месте из пяти — вопрос
        времени, а цена забывчивости — чужой текст в роли правил.

        `thinking` по умолчанию выключено, и это не экономия на качестве.
        Замер на разборе новости: с рассуждением модель израсходовала все
        2048 токенов ответа на мысли вслух и вернула пустое содержимое за
        $0.00028; без него — 114 токенов и верный ответ за $0.000034. Разбор
        по схеме — не та задача, где размышление что-то добавляет.

        Но повадка эта не общая: `gemini-3.5-flash` отвечает на попытку
        отключить рассуждение отказом с четырёхсотым кодом. Поэтому поле
        снимается само, когда провайдер на него жалуется, — иначе смена
        модели в настройке молча убивала бы целый шаг конвейера.
        """
        payload: dict[str, Any] = {
            "model": model or settings.news_triage_model,
            "temperature": TEMPERATURE,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": f"{GUARD}\n\n{system}"},
                {"role": "user", "content": user},
            ],
            "usage": {"include": True},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__.lower(),
                    "strict": True,
                    "schema": _schema_of(schema),
                },
            },
        }
        if not thinking:
            payload["reasoning"] = {"enabled": False}

        last: Exception | None = None
        request = payload
        for attempt in range(RETRIES + 1):
            raw = await self._call(request)
            try:
                return self._parse(schema, raw)
            except ValidationError as exc:
                last = exc
                log.warning("news_llm_unparsable", attempt=attempt, error=str(exc)[:200])
                request = _with_complaint(payload, raw, exc)
            except (ModelRefusedError, json.JSONDecodeError) as exc:
                # Обрывок JSON исправлять нечего, а ответ с канарейкой — след
                # чужих указаний, и показывать его модели снова нельзя: повтор
                # идёт с чистого листа.
                last = exc
                log.warning("news_llm_unparsable", attempt=attempt, error=str(exc)[:200])
                request = payload
        raise ModelRefusedError(str(last))

    @staticmethod
    def _parse[T: BaseModel](schema: type[T], raw: str) -> T:
        """Разбирает ответ и проверяет, что модель не увели."""
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            # Ответ не разбирается вовсе. Это отказ шага, а не результат:
            # модель, которая «почти ответила», в новостях хуже той, которая
            # не ответила, — второе видно, первое нет.
            raise ModelRefusedError(f"ответ не разбирается: {exc}") from exc
        # Канарейка ищется в разобранном ответе, а не в сырой строке.
        # Провайдер вправе экранировать не-ASCII, и тогда в строке лежит
        # `\u043a\u0430...` вместо самой фразы — проверка по сырому тексту
        # молча пропустила бы увод. Фраза кириллическая, так что это не
        # теоретический случай.
        if leaked(json.dumps(parsed, ensure_ascii=False)):
            raise ModelRefusedError("ответ содержит канарейку")
        return schema.model_validate(parsed)

    @staticmethod
    async def _send(
        http: httpx.AsyncClient,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> dict[str, Any]:
        """Запрос к провайдеру с уступкой модели, требующей рассуждения.

        Модель, требующая рассуждения, отвергает запрос целиком. Узнать об
        этом заранее нельзя — в списке моделей такого признака нет, — поэтому
        уступка делается по факту отказа и запрос повторяется один раз.

        Уступка именно наименьшая, а не «как хочешь». Рассуждение тратит тот
        же бюджет, что и ответ, и запрос без ограничений возвращает обрезанный
        JSON — видимый ответ не помещается в остаток. Поэтому проси
        наименьшее усилие и дай запас сверх прежнего предела.
        """
        url = f"{settings.openrouter_base_url}/chat/completions"
        response = await http.post(url, json=payload, headers=headers)
        if response.status_code == httpx.codes.BAD_REQUEST and "reasoning" in payload:
            if _THINKING_REQUIRED not in response.text.lower():
                response.raise_for_status()
            log.info("news_llm_thinking_required", model=payload.get("model"))
            asked = payload.get("max_tokens")
            retry = dict(payload)
            retry["reasoning"] = _LEAST_THINKING
            if isinstance(asked, int):
                retry["max_tokens"] = asked + _THINKING_HEADROOM
            response = await http.post(url, json=retry, headers=headers)
        response.raise_for_status()
        parsed: dict[str, Any] = response.json()
        return parsed

    async def _call(self, payload: dict[str, Any]) -> str:
        """Запрос к провайдеру; возвращает текст ответа как есть."""
        key = settings.openrouter_api_key
        if key is None:
            raise ModelRefusedError("ключ OpenRouter не настроен")

        headers = {
            "Authorization": f"Bearer {key.get_secret_value()}",
            "HTTP-Referer": settings.site_url,
            "X-Title": settings.project_name,
        }
        client = self._client
        owned = client is None
        http = client or httpx.AsyncClient(timeout=TIMEOUT)
        try:
            body = await self._send(http, payload, headers)
        except httpx.HTTPError as exc:
            log.warning("news_llm_failed", error=str(exc)[:200])
            raise ModelRefusedError(f"провайдер недоступен: {exc}") from exc
        finally:
            if owned:
                await http.aclose()

        usage = body.get("usage") or {}
        self.spent_usd += float(usage.get("cost") or 0.0)

        choices = body.get("choices") or []
        if not choices:
            raise ModelRefusedError("пустой ответ провайдера")
        content = choices[0].get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise ModelRefusedError("ответ без содержимого")
        return content
