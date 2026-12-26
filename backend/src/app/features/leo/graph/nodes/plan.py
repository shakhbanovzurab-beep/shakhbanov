"""Узел `plan`: явный план шагами.

План — артефакт состояния, а не мысль внутри ответа. Он показывается читателю
по мере работы и переигрывается, когда появляются новые факты. На долгой задаче
это единственное, что отличает работающего агента от оборванной связи.

Один короткий вызов модели без инструментов. Просить план тем же ходом, что и
действие, нельзя: модель начала бы выполнять, не составив, и план стал бы
пересказом уже сделанного.

План составляется там, где есть чем действовать, — то есть когда на странице
открыты интерактивные блоки. Вопрос «где почитать про оконные функции» решается
поиском в один-два хода, и лишний вызов модели стоил бы читателю секунды
ожидания на ровном месте. Условие структурное, а не по словам вопроса: разбор
намерения регулярками эта система уже проходила и от него отказалась.
"""

import re
from typing import Any

from langgraph.runtime import Runtime

from app.features.leo.completion import Final
from app.features.leo.graph import events
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState, PlanStep
from app.features.leo.i18n import Phrase
from app.features.leo.language import fits_line
from app.features.leo.llm import LLMUnavailableError
from app.shared.enums import Locale

# Больше шести шагов — это не план, а пересказ задачи. Меньше одного не бывает:
# ответить словами тоже шаг.
MAX_STEPS = 6
# Плану хватает пары сотен токенов. Длинный план дорог и бесполезен: он всё
# равно переигрывается на первом же факте.
PLAN_TOKENS = 300

_NUMBERING = re.compile(r"^\s*(?:\d+[.)]|[-*—])\s*")

# Сколько последних наблюдений показывать при переигрывании. Плану нужны свежие
# факты, а не вся история хода: она уже привела туда, где план застрял.
FACTS = 6

_ASK_RU = """\
Составь короткий план работы над вопросом читателя. Одна строка — один шаг.
Не больше {limit} шагов, без нумерации и без пояснений.

Шаг — это действие, а не намерение: «прочитать условие задания», «написать
запрос в блок b1», «запустить и посмотреть результат», «отправить на проверку».
Если вопрос отвечается словами, план из одного шага — так и напиши. Шаги пиши
по-русски, на каком бы языке ни спросили.
"""

_HAPPENED = Phrase("Что уже произошло:", "What has happened so far:")
_WORKED = Phrase("получилось", "worked")
_FAILED = Phrase("не вышло", "failed")
_GUESS = Phrase("Непроверенная гипотеза: {guess}", "Unverified hypothesis: {guess}")
_OTHER_PLAN = Phrase(
    "Составь другой план, а не тот же самый.",
    "Draft a different plan, not the same one.",
)

_ASK_EN = """\
Draft a short plan for the reader's question. One line per step.
No more than {limit} steps, no numbering, no explanations.

A step is an action, not an intention: "read the exercise statement", "write
the query into block b1", "run it and look at the result", "send it to the
checker". If the question is answered in words, a one-step plan is the right
answer. Write the steps in English, whatever language the question is in.
"""


def facts(state: LeoState, locale: Locale) -> str:
    """Чем кончились последние действия — для переигрывания плана.

    Прежний план завёл агента туда, где он топчется, и составлять новый по
    одному лишь вопросу читателя значило бы получить тот же самый план. §8
    требует обновлять план по фактам — вот они.
    """
    recent = state.observations[-FACTS:]
    lines = "\n".join(
        f"{(_WORKED if item.ok else _FAILED)(locale)}: {item.tool} — {item.detail[:200]}"
        for item in recent
    )
    guess = "\n" + _GUESS(locale, guess=state.hypothesis) if state.hypothesis else ""
    return f"\n\n{_HAPPENED(locale)}\n{lines}{guess}\n\n{_OTHER_PLAN(locale)}"


def parse(text: str) -> list[PlanStep]:
    """Разбирает ответ модели в шаги плана.

    Нумерацию и маркеры списка модель ставит, что бы ей ни говорили, поэтому
    они снимаются здесь, а не требуются от неё.
    """
    steps: list[PlanStep] = []
    for line in text.splitlines():
        cleaned = _NUMBERING.sub("", line).strip()
        if not cleaned:
            continue
        steps.append(PlanStep(id=len(steps) + 1, text=cleaned[:200]))
        if len(steps) == MAX_STEPS:
            break
    if steps:
        steps[0].status = "active"
    return steps


async def plan(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Спрашивает у модели план и показывает его читателю.

    Сбой планирования не срывает ход: без плана агент работает как раньше, а
    отказать читателю из-за неудавшегося вспомогательного вызова было бы
    несоразмерно.
    """
    if state.page is None or not state.page.blocks:
        return {"plan": []}

    context = runtime.context
    write = runtime.stream_writer
    template = _ASK_EN if context.locale == Locale.EN else _ASK_RU

    # Первый план строится по вопросу, переигранный — ещё и по тому, что
    # успело выясниться.
    again = state.replans > 0
    asked = state.question + (facts(state, context.locale) if again else "")

    collected = ""
    try:
        async for chunk in context.llm.stream(
            [
                {"role": "system", "content": template.format(limit=MAX_STEPS)},
                {"role": "user", "content": asked},
            ],
            max_tokens=PLAN_TOKENS,
            temperature=0.2,
        ):
            if isinstance(chunk, Final):
                collected = chunk.completion.content
    except LLMUnavailableError:
        return {"plan": []}

    # План читатель видит строками шагов. Написанный не на его языке — это
    # чужой язык в панели: без плана агент работает как раньше.
    parsed = parse(collected)
    steps = parsed if all(fits_line(step.text, context.locale) for step in parsed) else []
    if again and steps:
        write(events.step(context.say(Phrase("Новый план:", "New plan:"))))
    for step in steps:
        write(events.step(f"{step.id}. {step.text}"))
    return {"plan": steps, "replans": state.replans + 1}
