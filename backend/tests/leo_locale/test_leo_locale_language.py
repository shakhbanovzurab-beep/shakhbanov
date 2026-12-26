"""Языковая изоляция: ответ — на языке версии сайта, а не на языке вопроса.

Промпт просит модель отвечать на языке сайта, но промпт — просьба. Язык
готового ответа проверяет код: ответ не на том языке один раз возвращается
переписать, второй раз заменяется отказом на языке читателя. И в поток он не
просачивается даже кусками: языковые ворота не пускают чужой текст в панель.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.leo.graph.events import AgentEvent
from app.features.leo.graph.nodes.respond import respond
from app.features.leo.graph.nodes.verify import WRONG_LANGUAGE, WRONG_LANGUAGE_FALLBACK, verify
from app.features.leo.graph.state import LeoState
from app.features.leo.language import StreamGate, fits, fits_line, prose
from app.features.leo.models import Conversation
from app.shared.enums import Locale
from tests.leo_harness import context, runtime, texts

RUSSIAN = (
    "Оконная функция считает значение по набору строк, связанных с текущей, "
    "и не схлопывает их в одну, как это делает GROUP BY."
)
ENGLISH = (
    "A window function computes a value over a set of rows related to the current "
    "one and does not collapse them into one row the way GROUP BY does."
)
RUSSIAN_WITH_CODE = (
    "Возьмите pandas и сгруппируйте выручку по месяцам:\n\n"
    "```python\ndf.groupby(df['date'].dt.to_period('M'))['revenue'].sum().plot()\n```\n\n"
    "Метод `groupby` вернёт `DataFrameGroupBy`, а `sum` сложит выручку."
)


@pytest.fixture
async def english_thread(session: AsyncSession) -> Conversation:
    """Диалог английской версии сайта."""
    row = Conversation(anonymous_id="guest-en", locale=Locale.EN)
    session.add(row)
    await session.commit()
    await session.refresh(row, ["messages"])
    return row


def test_answers_are_judged_by_the_site_language() -> None:
    assert fits(RUSSIAN, Locale.RU)
    assert fits(ENGLISH, Locale.EN)
    assert not fits(ENGLISH, Locale.RU)
    assert not fits(RUSSIAN, Locale.EN)


def test_code_and_formulas_do_not_count_against_a_russian_answer() -> None:
    """Латиница в коде, формулах и именах библиотек законна в русском ответе."""
    assert fits(RUSSIAN_WITH_CODE, Locale.RU)
    assert "groupby(" not in prose(RUSSIAN_WITH_CODE)


def test_english_answer_tolerates_no_cyrillic_even_in_code() -> None:
    """Русский комментарий в коде английского ответа — тот же чужой язык."""
    answer = f"{ENGLISH}\n\n```python\nx = 1  # считаем выручку\n```"

    assert not fits(answer, Locale.EN)


def test_a_cyrillic_address_does_not_count() -> None:
    """Адрес — не текст ответа: кириллица в нём не делает ответ русским."""
    assert fits(f"{ENGLISH} See https://ru.wikipedia.org/wiki/Окно.", Locale.EN)


def test_too_short_to_judge_passes() -> None:
    assert fits("OK.", Locale.RU)
    assert fits_line("SQL", Locale.RU)
    assert not fits_line("Пишу запрос", Locale.EN)


def test_the_gate_hides_russian_from_the_english_stream() -> None:
    gate = StreamGate(Locale.EN)

    shown = [gate.admit(piece) for piece in ["The answer ", "is ", "ответ ", "here."]]

    assert shown == ["The answer ", "is ", "", ""]
    assert gate.showing is False


def test_the_gate_holds_russian_text_until_it_can_judge() -> None:
    gate = StreamGate(Locale.RU)

    first = gate.admit("Оконная ")
    second = gate.admit("функция считает")

    assert first == ""
    assert second == "Оконная функция считает"
    assert gate.admit(" значение") == " значение"


def test_the_gate_keeps_english_out_of_the_russian_stream() -> None:
    gate = StreamGate(Locale.RU)

    shown = "".join(gate.admit(piece) for piece in ENGLISH.split(" "))

    assert shown == ""
    assert gate.showing is False


async def test_a_wrong_language_answer_is_sent_back_once(
    session: AsyncSession,
    english_thread: Conversation,
) -> None:
    """Первый ответ не на том языке возвращается переписать — по-английски."""
    events: list[AgentEvent] = []
    state = LeoState(answering=True, answer=RUSSIAN)

    command = await verify(
        state,
        runtime(context(session, english_thread, locale=Locale.EN), events),
    )

    assert command.goto == "reason"
    assert command.update is not None
    assert command.update["relanguaged"] == 1
    assert command.update["messages"][-1] == {
        "role": "system",
        "content": WRONG_LANGUAGE(Locale.EN),
    }
    assert texts(events, "step") == ["Rewriting the answer in English…"]


async def test_a_second_wrong_language_answer_becomes_a_refusal(
    session: AsyncSession,
    english_thread: Conversation,
) -> None:
    state = LeoState(answering=True, answer=RUSSIAN, relanguaged=1)

    command = await verify(state, runtime(context(session, english_thread, locale=Locale.EN)))

    assert command.goto == "respond"
    assert command.update is not None
    assert command.update["answer"] == WRONG_LANGUAGE_FALLBACK(Locale.EN)


async def test_a_right_language_answer_goes_through(
    session: AsyncSession,
    english_thread: Conversation,
) -> None:
    state = LeoState(answering=True, answer=ENGLISH)

    command = await verify(state, runtime(context(session, english_thread, locale=Locale.EN)))

    assert command.goto == "respond"


async def test_respond_never_hands_over_a_foreign_answer(
    session: AsyncSession,
    english_thread: Conversation,
) -> None:
    """Ход, оборванный пределом раньше проверки, всё равно не отдаёт чужой язык."""
    state = LeoState(answer=RUSSIAN, stop_reason="step_budget", steps=8)

    update = await respond(state, runtime(context(session, english_thread, locale=Locale.EN)))

    assert update["answer"].startswith(WRONG_LANGUAGE_FALLBACK(Locale.EN))
    assert "out of moves" in update["answer"]
    assert "Оконная" not in update["answer"]
