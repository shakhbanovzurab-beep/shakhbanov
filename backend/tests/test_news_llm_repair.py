"""Повтор ответа, не прошедшего схему: модель узнаёт, что именно не так.

Первая редакция повторяла запрос дословно — тот же промт, та же нулевая
температура, — и второй ответ повторял ошибку первого. На живом прогоне автор
дважды подряд написал лид длиннее 200 знаков, и событие, прошедшее отбор,
осталось без статьи.
"""

import json
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, Field, SecretStr

from app.core.config import settings
from app.features.news.llm import ModelRefusedError, Structured
from app.features.news.prompts import CANARY


class Note(BaseModel):
    """Схема с пределом длины — как у лида настоящей статьи."""

    lead: str = Field(max_length=20)
    tags: list[str]


@pytest.fixture(autouse=True)
def _key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ключ провайдера: без него клиент отказывает до всякого запроса."""
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("test-key"))


class _Model(httpx.AsyncBaseTransport):
    """Модель понарошку: отвечает заранее заданным и запоминает вопросы."""

    def __init__(self, *answers: str) -> None:
        self._answers = list(answers)
        self.seen: list[dict[str, Any]] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(json.loads(request.content))
        content = self._answers.pop(0) if self._answers else ""
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


async def _ask(model: _Model) -> Note:
    async with httpx.AsyncClient(transport=model) as client:
        return await Structured(client).ask(schema=Note, system="Напиши.", user="материал")


LONG = json.dumps({"lead": "лид, который не помещается в предел", "tags": []}, ensure_ascii=False)
SHORT = json.dumps({"lead": "короткий лид", "tags": []}, ensure_ascii=False)


async def test_the_retry_names_the_field_and_its_length() -> None:
    """Причина отказа уходит модели словами: поле, предел и сколько вышло."""
    model = _Model(LONG, SHORT)

    note = await _ask(model)

    assert note.lead == "короткий лид"
    retry = model.seen[1]["messages"]
    assert retry[:2] == model.seen[0]["messages"]
    assert retry[2] == {"role": "assistant", "content": LONG}
    assert retry[3]["role"] == "user"
    assert "lead" in retry[3]["content"]
    assert "20" in retry[3]["content"]
    assert f"сейчас {len('лид, который не помещается в предел')}" in retry[3]["content"]


async def test_the_complaint_does_not_repeat_the_value() -> None:
    """Сам текст поля уже лежит в ответе модели; дублировать его незачем."""
    model = _Model(LONG, SHORT)

    await _ask(model)

    assert "не помещается" not in model.seen[1]["messages"][3]["content"]


async def test_a_led_away_answer_is_never_shown_back() -> None:
    """Ответ с канарейкой — след чужих указаний; возвращать его модели нельзя."""
    leak = json.dumps({"lead": CANARY[:20], "tags": [CANARY]}, ensure_ascii=False)
    model = _Model(leak, leak)

    with pytest.raises(ModelRefusedError):
        await _ask(model)

    assert model.seen[1]["messages"] == model.seen[0]["messages"]


async def test_an_unparsable_answer_is_retried_from_scratch() -> None:
    """Обрывок JSON исправлять нечего — повтор идёт с чистого листа."""
    model = _Model("почти json", SHORT)

    await _ask(model)

    assert model.seen[1]["messages"] == model.seen[0]["messages"]


async def test_a_schema_failure_twice_is_still_a_refusal() -> None:
    """Подсказка даёт второй шанс, а не третий: предел повторов прежний."""
    model = _Model(LONG, LONG)

    with pytest.raises(ModelRefusedError):
        await _ask(model)

    assert len(model.seen) == 2
