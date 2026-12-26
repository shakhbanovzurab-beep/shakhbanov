"""Узел `verify`: единственный, кто вправе объявить шаг выполненным.

Через него проходит любой путь к ответу — и после инструментов, и когда модель
считает, что готова отвечать словами. Пропустить его нельзя: иначе «готово» и
«работает» уезжали бы читателю без единого исполненного результата, а это,
по §13 постановки, запрещено прямо.

Здесь же стоят все тормоза §9. Достигнутый предел — это остановка с
объяснением: причина попадает в состояние, в трассу и в ответ.
"""

import time
from typing import Literal

from langgraph.runtime import Runtime
from langgraph.types import Command, StreamWriter

from app.core.config import settings
from app.features.leo.graph import events, limits
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState
from app.features.leo.i18n import Phrase
from app.features.leo.language import fits
from app.shared.enums import Locale

# Пределы, из которых есть выход, кроме остановки. Все три говорят одно: агент
# упёрся не в бюджет, а в собственный план — чинит не то, ходит не туда,
# стоит на месте. Такой план надо переиграть по фактам (§8), а не доводить
# читателя до «остановился, не закончив».
RECOVERABLE = frozenset({"debug_on_step", "circling", "plan_stalled"})

# Чем возвращают модель доделывать. Ровно один раз за ход: помочь — помощь,
# спорить с моделью каждый раз — способ никогда не ответить читателю.
NUDGE = Phrase(
    "Ты изменил код, но ни разу не запустил его. Непроверенный код решением "
    "не считается: запусти блок и посмотри, что вернулось. Если это задание — "
    "после успешного запуска отправь его на проверку.",
    "You changed the code but never ran it. Unverified code is not a solution: run the "
    "block and look at what came back. If it is an exercise, send it to the checker "
    "after a successful run.",
)

# Что сказать модели, когда отказала среда, а не код. §11: нет исполнителя —
# объяснение и работа без запуска. Ждать, что песочница поднимется посреди
# хода, незачем, а чинить в ответ на её отказ нечего.
BLOCKED = Phrase(
    "Запуск не состоялся: не сработала учебная среда, а не твой код. Чинить "
    "тут нечего и запускать заново незачем. Объясни читателю, что среда сейчас "
    "не считает, и доведи разбор словами: покажи код и скажи, что он "
    "непроверенный. Выдавать непроверенное за проверенное нельзя.",
    "The run did not happen: the lab failed, not your code. There is nothing to fix and "
    "no point running again. Tell the reader the lab is not computing right now and carry "
    "the explanation in words: show the code and say it is unverified. Never pass off the "
    "unverified as verified.",
)

# Чем возвращают модель, ответившую не на языке сайта. Язык сайта задан
# адресом страницы, а не языком вопроса, и модели это говорится прямо.
WRONG_LANGUAGE = Phrase(
    "Ответ выше написан не по-русски. Перепиши его целиком по-русски: язык этой "
    "версии сайта — русский, на каком бы языке ни спросили. Примеры, комментарии в "
    "коде, подписи диаграмм и шапки таблиц — тоже по-русски. Не упоминай английскую "
    "версию сайта и не ссылайся на неё.",
    "The answer above is not in English. Rewrite it entirely in English: this version of "
    "the site is English, whatever language the question was asked in. Examples, code "
    "comments, chart labels and table headers in English too. Do not mention or link to "
    "the Russian version of the site.",
)
# Что получает читатель, если и второй ответ пришёл не на его языке.
WRONG_LANGUAGE_FALLBACK = Phrase(
    "Не получилось собрать ответ на русском языке. Попробуйте переформулировать вопрос.",
    "I could not put together an answer in English. Please try rephrasing the question.",
)
STOPPING = Phrase("Останавливаюсь: {reason}", "Stopping: {reason}")

# Сколько отказов среды терпеть. Первый — повод объяснить и работать без
# запуска, второй — повод остановиться: третьего объяснения читателю не нужно.
MAX_BLOCKED = 2


def unproven(state: LeoState) -> bool:
    """Правка есть, доказательства нет.

    Самый частый и самый дорогой способ соврать читателю: написать код и
    объявить задачу решённой, не запустив его ни разу.

    Отказавшая среда — исключение, и единственно возможное: требовать запуска
    там, где запускать нечем, значит гонять агента по кругу до исчерпания
    бюджета. Тогда правильный ответ — назвать код непроверенным, а не молчать.
    """
    if state.blocked_runs:
        return False
    edited = any(item.kind == "edit" and item.ok for item in state.observations)
    proven = any(item.kind in {"run", "check"} and item.ok for item in state.observations)
    return edited and not proven and state.pushbacks == 0


def just_blocked(state: LeoState) -> bool:
    """Среда отказала, и модель об этом ещё не знает.

    Сверка по отметке, а не по последнему наблюдению: наблюдение об отказе из
    состояния никуда не девается, и без отметки указание повторялось бы на
    каждом заходе в узел, а ход крутился бы вокруг него до исчерпания бюджета.
    """
    return state.blocked_runs > state.blocked_told


def recoverable(state: LeoState, reason: str) -> bool:
    """Можно ли ещё переиграть план вместо остановки.

    Переигрывать бесконечно нельзя: перебор планов — то же зацикливание, только
    на уровень выше. Поэтому попытка ограничена, и исчерпав её, агент
    останавливается с той самой причиной, из-за которой переигрывал.
    """
    return reason in RECOVERABLE and state.replans <= settings.leo_max_replans


Route = Command[Literal["plan", "reason", "respond"]]


def braked(state: LeoState, elapsed: float, write: StreamWriter, locale: Locale) -> Route | None:
    """Тормоза §9 и §11: остановка, переигрывание плана, отказ среды.

    Собраны в одном месте и проверяются по порядку — от того, что читателю
    объяснимее, к тому, что общее. `None` — ни один не сработал, и работа
    продолжается.
    """
    # Причину мог назначить `act` — повтором или исчерпанным бюджетом.
    if state.stop_reason is not None:
        write(events.step(STOPPING(locale, reason=limits.explain(state.stop_reason, locale))))
        return Command(goto="respond")

    if state.blocked_runs >= MAX_BLOCKED:
        # Среда отказала не раз и не два. Дальше это уже не «попробуем ещё», а
        # трата времени читателя на ожидание того, что не поднимется.
        write(events.step(STOPPING(locale, reason=limits.explain("environment", locale))))
        return Command(update={"stop_reason": "environment"}, goto="respond")

    stopped = limits.exhausted(state, elapsed)
    if stopped is None:
        return None

    if recoverable(state, stopped):
        replanning = Phrase("Переигрываю план: {reason}", "Replanning: {reason}")
        write(events.step(replanning(locale, reason=limits.explain(stopped, locale))))
        # Счётчики, из-за которых сработал предел, обнуляются вместе с планом:
        # новый план отвечает за себя, а не за метания вокруг прежнего.
        return Command(
            update={
                "debug_on_step": 0,
                "plan_moved_at": state.steps,
                "circle_from": len(state.actions),
            },
            goto="plan",
        )

    write(events.step(STOPPING(locale, reason=limits.explain(stopped, locale))))
    return Command(update={"stop_reason": stopped}, goto="respond")


def wrong_language(state: LeoState, locale: Locale, write: StreamWriter) -> Route | None:
    """Ответ не на языке сайта: один раз переписать, второй — отказ.

    Строка шага уходит не для красоты: интерфейс, получив шаг, стирает
    показанный кусок ответа, и текст не на том языке не остаётся висеть в
    панели, пока модель пишет новый.
    """
    if not state.answer or fits(state.answer, locale):
        return None
    if state.relanguaged == 0:
        retry = Phrase("Переписываю ответ по-русски…", "Rewriting the answer in English…")
        write(events.step(retry(locale)))
        return Command(
            update={
                "answering": False,
                "relanguaged": 1,
                "messages": [
                    *state.messages,
                    {"role": "assistant", "content": state.answer},
                    {"role": "system", "content": WRONG_LANGUAGE(locale)},
                ],
            },
            goto="reason",
        )
    return Command(
        update={"answer": WRONG_LANGUAGE_FALLBACK(locale), "relanguaged": state.relanguaged + 1},
        goto="respond",
    )


async def verify(state: LeoState, runtime: Runtime[LeoContext]) -> Route:
    """Сверяет сделанное с задачей и решает: продолжать или остановиться."""
    context = runtime.context
    write = runtime.stream_writer

    halt = braked(state, time.perf_counter() - context.started, write, context.locale)
    if halt is not None:
        return halt

    if just_blocked(state):
        # Не чинить и не запускать заново, а объяснить и работать словами.
        unanswered = Phrase(
            "Среда не ответила — разбираю без запуска…",
            "The lab did not answer — working it through without a run…",
        )
        write(events.step(context.say(unanswered)))
        return Command(
            update={
                "answering": False,
                "blocked_told": state.blocked_runs,
                "messages": [*state.messages, {"role": "system", "content": context.say(BLOCKED)}],
            },
            goto="reason",
        )

    if not state.answering:
        # Инструменты отработали, разбор сделан — слово снова за моделью.
        return Command(goto="reason")

    if unproven(state):
        write(events.step(context.say(Phrase("Проверяю сделанное…", "Checking what was done…"))))
        return Command(
            update={
                "answering": False,
                "pushbacks": state.pushbacks + 1,
                "messages": [*state.messages, {"role": "system", "content": context.say(NUDGE)}],
            },
            goto="reason",
        )

    return wrong_language(state, context.locale, write) or Command(goto="respond")
