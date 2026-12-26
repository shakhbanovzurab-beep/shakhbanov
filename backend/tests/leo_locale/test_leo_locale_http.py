"""Языковая изоляция на границе API: язык обращения, страница и поток целиком.

Язык обращения приходит явным `?locale=`, язык страницы — маршрутом её
снимка. Разойтись им нельзя: отказ уходит кодом ответа до начала потока. А
английский поток от первого события до последнего не содержит ни одной
кириллической буквы — даже когда модель сначала ответила по-русски.
"""

import json
import re
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.features.leo import agent, router
from app.features.posts.models import Post
from tests.leo_fakes import ScriptedLLM, answer, wants

API = "/api/v1/leo"
CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def _texts(stream: str) -> list[str]:
    """Все строки, которые поток отдал интерфейсу, — разобранные из JSON."""
    found: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    for line in stream.splitlines():
        if line.startswith("data:"):
            walk(json.loads(line.removeprefix("data:").strip()))
    return found


@pytest.mark.parametrize("endpoint", ["stream", "messages"])
async def test_a_page_of_the_other_version_is_refused(client: AsyncClient, endpoint: str) -> None:
    """Английское обращение со страницы русской версии — отказ кодом, а не поток."""
    response = await client.post(
        f"{API}/{endpoint}?locale=en",
        json={"question": "What is a vector?", "page": {"route": "/blog/ponyatie-vektora"}},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "leo_locale_mismatch"
    # Сообщение — на языке страницы, которую читатель видит.
    assert "другой языковой версии" in response.json()["error"]["message"]


async def test_a_russian_request_from_an_english_page_is_refused(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/stream",
        json={"question": "Что такое вектор?", "page": {"route": "/en/blog/what-is-a-vector"}},
    )

    assert response.status_code == 409
    assert not CYRILLIC.search(response.json()["error"]["message"])


async def test_a_matching_page_is_accepted(client: AsyncClient) -> None:
    response = await client.post(
        f"{API}/stream?locale=en",
        json={"question": "What is a vector?", "page": {"route": "/en/blog/what-is-a-vector"}},
    )

    assert response.status_code == 200


async def test_refusals_reach_the_english_reader_in_english(client: AsyncClient) -> None:
    """Модель недоступна — и об этом английскому читателю говорят по-английски."""
    response = await client.post(f"{API}/stream?locale=en", json={"question": "Hello"})

    said = _texts(response.text)
    assert "Leo is unavailable right now, please try again later." in said
    assert not any(CYRILLIC.search(text) for text in said)


async def test_english_stream_carries_no_cyrillic_from_start_to_end(
    client: AsyncClient,
    session: AsyncSession,
    bilingual: Post,
    russian_only: Post,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Сквозной прогон графа: поиск, ответ по-русски, переписанный ответ, ссылки.

    Модель ищет, отвечает по-русски, получает возврат и отвечает по-английски
    со ссылками на русские слаги. Читатель не видит ни русского ответа — даже
    кусками, — ни русских адресов: ссылка на материал с английской версией
    ведёт на неё, ссылка на материал без неё снимается.
    """
    llm = ScriptedLLM(
        [
            wants("search_blog", {"query": "vector"}),
            answer("Вектор — это упорядоченный набор чисел, у которого есть длина и направление."),
            answer(
                "A vector is an ordered list of numbers. Start with "
                "[the post](/blog/ponyatie-vektora), then [the crowd]"
                "(/blog/lebon-psihologiya-narodov-i-mass).",
            ),
        ],
    )
    monkeypatch.setattr(agent, "OpenRouterClient", lambda: llm)
    # Инструменты берут себе отдельные сессии из фабрики приложения; в тесте
    # она обязана смотреть в ту же базу, что и сессия теста.
    monkeypatch.setattr(router, "session_factory", async_sessionmaker(session.bind))

    response = await client.post(
        f"{API}/stream?locale=en",
        json={"question": "Что такое вектор?", "page": {"route": "/en/blog/what-is-a-vector"}},
    )

    said = _texts(response.text)
    assert response.status_code == 200
    assert not [text for text in said if CYRILLIC.search(text)]
    assert "Searching the blog…" in said
    assert "Rewriting the answer in English…" in said
    joined = " ".join(said)
    assert "/en/blog/ponyatie-vektora-en" in joined
    assert "lebon-psihologiya" not in joined
    assert "then the crowd." in joined
    # Модели вернули именно английский запрос переписать.
    assert "The answer above is not in English" in json.dumps(llm.calls[-1])


async def test_english_lab_turn_carries_no_cyrillic(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ход по странице с блоками: план, чтение страницы и блока — всё по-английски.

    На странице лежит задание с русским условием: английскому читателю его
    условие не пересказывается ни шагом, ни ответом.
    """
    llm = ScriptedLLM(
        [
            answer("Read the page\nRead the notebook"),
            wants("get_page_context", {}),
            wants("get_block", {"block_id": "ex"}),
            answer("The notebook has one cell, and the exercise has no English statement yet."),
        ],
    )
    monkeypatch.setattr(agent, "OpenRouterClient", lambda: llm)
    monkeypatch.setattr(router, "session_factory", async_sessionmaker(session.bind))
    page = {
        "route": "/en/lab",
        "blocks": [
            {
                "id": "ex",
                "kind": "exercise",
                "title": "Актёры 1977 года",
                "language": "sql",
                "exercise": {
                    "id": "sql-actors",
                    "title": "Актёры 1977 года",
                    "statement": "Найдите актёров 1977 года.",
                },
            },
            {"id": "nb", "kind": "notebook", "title": "Notebook", "language": "python"},
        ],
    }

    response = await client.post(
        f"{API}/stream?locale=en",
        json={"question": "What is on this page?", "page": page},
    )

    said = _texts(response.text)
    assert response.status_code == 200
    assert not [text for text in said if CYRILLIC.search(text)]
    assert "1. Read the page" in said
    assert "Looking at what is open…" in said
    # Модели условие тоже не пересказано: в её диалоге нет кириллицы.
    assert not CYRILLIC.search(json.dumps(llm.calls[-1][1:], ensure_ascii=False))
