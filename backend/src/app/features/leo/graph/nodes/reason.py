"""Узел `reason`: один ход модели.

Текст уходит читателю кусками по мере генерации — ответ виден с первых
токенов, а не после того, как модель договорит. Готовые блоки подменяют
накопленный текст на переводах строки: блок не может закончиться посреди
строки, и пересобирать разбор на каждом токене незачем.
"""

import json
from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import StreamWriter

from app.features.leo.completion import Completion, Final, ReasoningDelta, TextDelta
from app.features.leo.composer import compose_stream
from app.features.leo.graph import events
from app.features.leo.graph.context import LeoContext
from app.features.leo.graph.state import LeoState, ToolRequest
from app.features.leo.i18n import Phrase
from app.features.leo.language import StreamGate, fits_line
from app.features.leo.links import masked
from app.features.leo.tools import merged_schemas

# Сколько букв гипотезы хранить. Это одна фраза «почему сломалось», а не
# пересказ разбора: длинная гипотеза — признак того, что её не сформулировали.
MAX_HYPOTHESIS = 300
HYPOTHESIS = Phrase("Гипотеза: {guess}", "Hypothesis: {guess}")


def hypothesis_of(state: LeoState, completion: Completion) -> str:
    """Гипотеза о причине последней ошибки — словами модели.

    §7 требует формулировать её словами и класть в состояние и в трассу.
    Отдельного инструмента для этого не нужно и не должно быть: слова, которые
    модель пишет перед тем, как править код, и есть гипотеза. Берётся только
    в круге дебага — вне его текст модели это ответ читателю, а не разбор
    падения, — и только когда ход продолжается вызовами.
    """
    if state.debug_on_step == 0 or not completion.tool_calls:
        return state.hypothesis

    lines = (line.strip() for line in (completion.content or "").splitlines())
    first = next((line for line in lines if line), "")
    return first[:MAX_HYPOTHESIS] if first else state.hypothesis


def assistant_turn(completion: Completion) -> dict[str, Any]:
    """Ход модели с вызовами инструментов — как его ждёт провайдер обратно.

    Аргументы возвращаются теми же, какими их прислала модель: без них
    следующий ход теряет контекст собственного вызова. Сериализуются они
    здесь же, потому что провайдер принимает строку, а не объект.
    """
    return {
        "role": "assistant",
        "content": completion.content or None,
        "tool_calls": [
            {
                "id": call.call_id,
                "type": "function",
                "function": {
                    "name": call.name,
                    "arguments": json.dumps(call.arguments, ensure_ascii=False),
                },
            }
            for call in completion.tool_calls
        ],
    }


class Listener:
    """Что из потока модели показать читателю и когда.

    Текст уходит читателю кусками по мере генерации, но через языковые
    ворота (`language.StreamGate`): кусок не на языке сайта читатель не
    увидит даже на мгновение, пока `verify` возвращает модель переписать.
    Готовые блоки подменяют накопленный текст на переводах строки.
    """

    def __init__(self, context: LeoContext, write: StreamWriter) -> None:
        self._context = context
        self._write = write
        self._gate = StreamGate(context.locale)
        self._buffer = ""
        # Что уже ушло читателю: живой текст без внутренних ссылок.
        self._sent = ""
        self._shown = 0
        self._thought = False

    def take(self, chunk: TextDelta | ReasoningDelta) -> None:
        """Разбирает очередной кусок потока."""
        if isinstance(chunk, ReasoningDelta):
            # Размышления не показываем дословно, но молчать о них нельзя:
            # рассуждающая модель думает секундами, и пустая панель читается
            # как оборванная связь. Строку меняем один раз.
            if not self._thought:
                self._thought = True
                self._write(events.step(self._context.thinking_label))
            return

        self._buffer += chunk.text
        self._gate.admit(chunk.text)
        if not self._gate.showing:
            return
        self._show(masked(self._buffer), newline="\n" in chunk.text)

    def _show(self, text: str, *, newline: bool) -> None:
        """Дописывает показанное; если показанное изменилось задним числом — пересобирает.

        Задним числом оно меняется, когда дописалась ссылка: её адрес из
        живого текста убирается, и уже отправленные куски перестают быть
        началом нового. Тогда уходит превью — интерфейс подменяет им всё
        показанное.
        """
        if text.startswith(self._sent):
            if len(text) > len(self._sent):
                self._write(events.delta(text[len(self._sent) :]))
            self._sent = text
            if not newline:
                return
        else:
            self._sent = text
            self._shown = -1
        ready, tail = compose_stream(text, self._context.locale)
        if len(ready) != self._shown:
            self._write(events.preview(ready, tail))
            self._shown = len(ready)


async def reason(state: LeoState, runtime: Runtime[LeoContext]) -> dict[str, Any]:
    """Спрашивает модель и раскладывает её ответ по состоянию.

    Инструменты, требующие слага, предлагаются только после поиска: выбрать их
    на первом ходу всё равно не из чего, а каждый предложенный инструмент
    модель обдумывает — и это время читателя.
    """
    context = runtime.context
    write = runtime.stream_writer
    schemas = merged_schemas(
        context.toolbox,
        context.page_tools,
        context.client_tools,
        after_lookup=bool(state.trace),
    )

    completion: Completion | None = None
    listener = Listener(context, write)
    async for chunk in context.llm.stream(state.messages, tools=schemas):
        if isinstance(chunk, Final):
            completion = chunk.completion
        else:
            listener.take(chunk)

    if completion is None:
        # Поток кончился, не собрав хода. Считать это ответом нельзя, и
        # повторять вслепую — тоже: ход уже мог дойти до провайдера.
        return {"steps": state.steps + 1, "pending": [], "stop_reason": "no_completion"}

    requested = [
        ToolRequest(call_id=call.call_id, name=call.name, arguments=call.arguments)
        for call in completion.tool_calls
    ]
    update: dict[str, Any] = {
        "steps": state.steps + 1,
        "answer": completion.content,
        "pending": requested,
        "prompt_tokens": state.prompt_tokens + completion.prompt_tokens,
        "completion_tokens": state.completion_tokens + completion.completion_tokens,
        "cost_usd": state.cost_usd + completion.cost_usd,
        "model": completion.model or state.model,
    }
    # Ход с вызовами возвращается провайдеру целиком; ход без них — это уже
    # ответ, и дописывать его в диалог незачем: он уедет читателю блоками.
    if requested:
        update["messages"] = [*state.messages, assistant_turn(completion)]

    guess = hypothesis_of(state, completion)
    if guess and guess != state.hypothesis:
        update["hypothesis"] = guess
        announce(guess, context, write)
    return update


def announce(guess: str, context: LeoContext, write: StreamWriter) -> None:
    """Показывает гипотезу строкой шага.

    Гипотезу пишет модель, и читателю она уходит только на его языке: в
    состояние и в трассу она ложится в любом случае, а в панель — нет.
    """
    if fits_line(guess, context.locale):
        write(events.step(context.say(HYPOTHESIS, guess=guess)))
