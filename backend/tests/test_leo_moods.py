"""Мысли Leo в шапке панели.

Проверяется то, что видит читатель: шапка не пустует ни при пустом кэше, ни
при молчащем провайдере, а разбор ответа модели терпит её вольности.
"""

from dataclasses import dataclass, field
from typing import Any

import pytest

from app.features.leo.completion import Completion
from app.features.leo.llm import LLMUnavailableError, OpenRouterClient
from app.features.leo.moods import (
    FALLBACK,
    LOW_WATER,
    MAX_LENGTH,
    POOL_LIMIT,
    MoodService,
    _pool_key,
)
from app.shared.enums import Locale


@dataclass
class FakeRedis:
    """Множества и ключи в памяти: тесты не поднимают Redis."""

    sets: dict[str, set[str]] = field(default_factory=dict)
    keys: dict[str, str] = field(default_factory=dict)

    async def smembers(self, key: str) -> set[str]:
        """Содержимое множества."""
        return set(self.sets.get(key, set()))

    async def sadd(self, key: str, *values: str) -> int:
        """Добавляет значения в множество."""
        target = self.sets.setdefault(key, set())
        before = len(target)
        target.update(values)
        return len(target) - before

    async def scard(self, key: str) -> int:
        """Размер множества."""
        return len(self.sets.get(key, set()))

    async def spop(self, key: str, count: int) -> set[str]:
        """Вытесняет несколько случайных элементов."""
        target = self.sets.setdefault(key, set())
        dropped = set(sorted(target)[:count])
        target -= dropped
        return dropped

    async def expire(self, key: str, seconds: int) -> bool:
        """Срок жизни в памяти не отслеживается."""
        del seconds
        return key in self.sets or key in self.keys

    async def set(self, key: str, value: str, ex: int | None = None, nx: bool = False) -> bool:
        """Пишет значение; с nx — только если ключа ещё нет."""
        del ex
        if nx and key in self.keys:
            return False
        self.keys[key] = value
        return True


class ScriptedLLM(OpenRouterClient):
    """Заглушка провайдера: отдаёт заданный ответ или падает."""

    def __init__(self, content: str = "", error: Exception | None = None) -> None:
        super().__init__()
        self._content = content
        self._error = error
        self.calls = 0

    async def complete(self, messages: list[dict[str, Any]], **_: Any) -> Completion:
        """Считает вызовы и отвечает по сценарию."""
        del messages
        self.calls += 1
        if self._error is not None:
            raise self._error
        return Completion(content=self._content)


def service(redis: FakeRedis, llm: OpenRouterClient) -> MoodService:
    """Сервис на подставных кэше и провайдере."""
    return MoodService(redis, llm)  # type: ignore[arg-type]


# --- Что показывает шапка ---

VIEWER = "browser-1"


@pytest.mark.parametrize("locale", [Locale.RU, Locale.EN])
async def test_empty_pool_falls_back_to_written_thoughts(locale: Locale) -> None:
    """Пустой пул — не пустая шапка."""
    thought = await service(FakeRedis(), ScriptedLLM()).take(locale, VIEWER)

    assert thought in FALLBACK[locale]


async def test_pooled_thought_is_used() -> None:
    redis = FakeRedis(sets={_pool_key(Locale.RU): {"Пойду посчитаю облака."}})

    thought = await service(redis, ScriptedLLM()).take(Locale.RU, VIEWER)

    assert thought == "Пойду посчитаю облака."


async def test_a_thought_is_never_shown_twice() -> None:
    """Главное правило: одну мысль читатель видит один раз."""
    pool = {f"Мысль номер {index}." for index in range(6)}
    redis = FakeRedis(sets={_pool_key(Locale.RU): set(pool)})
    moods = service(redis, ScriptedLLM())

    shown = [await moods.take(Locale.RU, VIEWER) for _ in range(6)]

    assert sorted(shown) == sorted(pool)


async def test_another_reader_starts_afresh() -> None:
    """Список показанного свой у каждого браузера."""
    redis = FakeRedis(sets={_pool_key(Locale.RU): {"Единственная мысль."}})

    first = await service(redis, ScriptedLLM()).take(Locale.RU, "browser-1")
    second = await service(redis, ScriptedLLM()).take(Locale.RU, "browser-2")

    assert first == second == "Единственная мысль."


async def test_seen_thoughts_do_not_come_back_as_fallback() -> None:
    """Когда пул кончился, запасные тоже не повторяются."""
    redis = FakeRedis()
    moods = service(redis, ScriptedLLM())

    shown = {await moods.take(Locale.RU, VIEWER) for _ in range(len(FALLBACK[Locale.RU]))}

    assert shown == set(FALLBACK[Locale.RU])


async def test_reader_without_id_still_gets_a_thought() -> None:
    """Нет идентификатора — нет и учёта, но мысль читатель получает."""
    redis = FakeRedis(sets={_pool_key(Locale.RU): {"Одна мысль."}})

    assert await service(redis, ScriptedLLM()).take(Locale.RU, None) == "Одна мысль."


# --- Пополнение пула ---


async def test_refill_stores_generated_thoughts() -> None:
    redis = FakeRedis()
    llm = ScriptedLLM('["Первая мысль.", "Вторая мысль."]')

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert redis.sets[_pool_key(Locale.RU)] == {"Первая мысль.", "Вторая мысль."}


async def test_full_pool_is_not_regenerated() -> None:
    """Пока читателю есть что показать, провайдера не беспокоят."""
    pool = {f"Мысль номер {index}." for index in range(LOW_WATER + 1)}
    redis = FakeRedis(sets={_pool_key(Locale.RU): pool})
    llm = ScriptedLLM('["Новая."]')

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert llm.calls == 0


async def test_pool_seen_to_the_end_is_refilled() -> None:
    """Пул полон, но читатель всё видел — значит, пора просить новые."""
    pool = {f"Мысль номер {index}." for index in range(LOW_WATER + 1)}
    redis = FakeRedis(sets={_pool_key(Locale.RU): set(pool)})
    moods = service(redis, ScriptedLLM())
    for _ in pool:
        await moods.take(Locale.RU, VIEWER)

    llm = ScriptedLLM('["Совсем новая."]')
    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert llm.calls == 1


async def test_pool_does_not_grow_past_the_limit() -> None:
    redis = FakeRedis(sets={_pool_key(Locale.RU): {f"Мысль {i}." for i in range(POOL_LIMIT)}})
    llm = ScriptedLLM('["Ещё одна.", "И ещё одна."]')

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert len(redis.sets[_pool_key(Locale.RU)]) == POOL_LIMIT


async def test_lock_keeps_a_crowd_away_from_the_provider() -> None:
    """Второй запрос подряд не идёт к модели: первый занял замок."""
    redis = FakeRedis()
    llm = ScriptedLLM(error=LLMUnavailableError("провайдер молчит"))

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)
    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert llm.calls == 1


async def test_silent_provider_leaves_the_pool_empty() -> None:
    """Неудачное пополнение не кладёт в пул пустоту."""
    redis = FakeRedis()

    await service(redis, ScriptedLLM(error=LLMUnavailableError("нет ключа"))).refill_if_needed(
        Locale.RU,
        VIEWER,
    )

    assert _pool_key(Locale.RU) not in redis.sets


# --- Разбор ответа модели ---


async def test_fenced_json_is_understood() -> None:
    redis = FakeRedis()
    llm = ScriptedLLM('```json\n["Мысль в ограде."]\n```')

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert redis.sets[_pool_key(Locale.RU)] == {"Мысль в ограде."}


async def test_plain_list_is_understood_too() -> None:
    """Модель ответила списком вместо JSON — партию не теряем."""
    redis = FakeRedis()
    llm = ScriptedLLM("- Первая мысль.\n2) Вторая мысль.")

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert redis.sets[_pool_key(Locale.RU)] == {"Первая мысль.", "Вторая мысль."}


async def test_too_long_thoughts_are_dropped() -> None:
    """Длинная мысль в шапку не влезет — она отбраковывается при разборе."""
    redis = FakeRedis()
    llm = ScriptedLLM(f'["{"а" * (MAX_LENGTH + 1)}", "Короткая."]')

    await service(redis, llm).refill_if_needed(Locale.RU, VIEWER)

    assert redis.sets[_pool_key(Locale.RU)] == {"Короткая."}
