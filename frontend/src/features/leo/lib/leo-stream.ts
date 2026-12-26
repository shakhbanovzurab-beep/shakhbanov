import type { Dispatch } from "react";

import { runLeoCommand } from "@/features/leo/lib/commands";
import type { LeoAction } from "@/features/leo/lib/leo-state";
import { readPageContext } from "@/features/leo/lib/page-context";
import type { Block, LeoCommand, StreamEvent, TextBlock } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";
import { readJsonEventStream } from "@/shared/lib/sse";

/**
 * Сколько команд подряд агенту позволено выполнить за один вопрос.
 *
 * Потолок графа стоит на бэкенде, но здесь свой: каждая команда — это ещё один
 * поток и ещё одна отрисовка, и зацикливание не должно упираться в браузер
 * читателя. Восьми хватает любому разумному ходу.
 */
const MAX_COMMANDS_PER_TURN = 8;

/** Слаг материала, если читатель стоит на странице статьи. */
function articleSlugOf(pathname: string): string | undefined {
  return /^(?:\/en)?\/blog\/([^/]+)\/?$/.exec(pathname)?.[1];
}

/** Всё, что ходу агента нужно от провайдера: язык, страница, ссылки и диалог с читателем. */
export type TurnEnvironment = {
  readonly locale: Locale;
  readonly pathname: string;
  readonly contextPostSlug: string | undefined;
  readonly dispatch: Dispatch<LeoAction>;
  readonly conversationId: { current: string | null };
  readonly aborter: { current: AbortController | null };
  readonly navigate: (href: string) => void;
  readonly askReader: (text: string, options: readonly string[]) => Promise<string | null>;
  readonly answer: (choice: string | null) => void;
};

/**
 * Читает SSE-поток контракта.
 *
 * События приходят в порядке `conversation` → (`step` | `delta` |
 * `preview`)* → `block`* → `done`. `delta` показывается сразу — ответ виден
 * с первых токенов; `preview` подменяет дописанную часть готовыми блоками,
 * поэтому код и формулы оформляются ещё до конца ответа.
 */
/**
 * Читает один поток ответа.
 *
 * Возвращает команду, на которой поток остановился, — или `null`, если ход
 * дошёл до ответа. Остановка на команде это не конец: агент ждёт, пока
 * интерфейс её выполнит и отчитается.
 */
async function readStream(
  response: Response,
  collected: Block[],
  env: TurnEnvironment,
): Promise<{ call_id: string; command: LeoCommand } | null> {
  const { dispatch, conversationId } = env;
  if (!response.ok || !response.body) throw new Error("stream failed");

  let awaiting: { call_id: string; command: LeoCommand } | null = null;
  type Payload = StreamEvent & { conversation_id?: string };
  for await (const payload of readJsonEventStream<Payload>(response.body)) {
    if ("conversation_id" in payload && payload.conversation_id) {
      conversationId.current = payload.conversation_id;
      dispatch({ type: "conversation", id: payload.conversation_id });
    } else if (payload.event === "step") {
      dispatch({ type: "step", text: payload.text });
    } else if (payload.event === "delta") {
      dispatch({ type: "delta", text: payload.text });
    } else if (payload.event === "preview") {
      dispatch({ type: "preview", blocks: payload.blocks, tail: payload.tail });
    } else if (payload.event === "command") {
      awaiting = { call_id: payload.call_id, command: payload.command };
    } else if (payload.event === "block") {
      collected.push(payload.block);
    } else if (payload.event === "done") {
      dispatch({ type: "answered", turn: { id: payload.message_id, blocks: collected } });
    }
  }
  return awaiting;
}

export async function runTurn(question: string, env: TurnEnvironment) {
  const { locale, pathname, contextPostSlug, dispatch, conversationId, aborter, navigate, askReader, answer } = env;
  const collected: Block[] = [];
  const controller = new AbortController();
  aborter.current = controller;
  try {
    // Язык — параметром адреса, явно: бэкенд больше не угадывает его по
    // браузеру, а ответ Leo, его ссылки и цитаты обязаны быть на языке
    // страницы, с которой задан вопрос.
    const response = await fetch(`/api/v1/leo/stream?locale=${locale}`, {
      method: "POST",
      signal: controller.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        conversation_id: conversationId.current,
        context_post_slug: contextPostSlug ?? articleSlugOf(pathname),
        page: readPageContext({
          route: pathname,
          articleSlug: contextPostSlug ?? articleSlugOf(pathname),
        }),
      }),
    });

    let awaiting = await readStream(response, collected, env);
    for (let done = 0; awaiting !== null && done < MAX_COMMANDS_PER_TURN; done += 1) {
      // Команда выполняется здесь, а квитанция уходит обратно: агент не
      // вправе сказать «сделал», не получив подтверждения.
      //
      // Разрушительное действие и вопрос агента спрашивают читателя одним и
      // тем же диалогом панели. Раньше подтверждения шли через штатный
      // `confirm` браузера: он не давал ни вариантов ответа, ни возможности
      // спросить о чём-то, кроме «да или нет», — а `ask_user` требует
      // именно выбора.
      const outcome = await runLeoCommand(awaiting.command, {
        locale,
        navigate,
        ask: askReader,
        articleSlug: contextPostSlug ?? articleSlugOf(pathname),
      });
      const next = await fetch(`/api/v1/leo/resume?locale=${locale}`, {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: conversationId.current,
          call_id: awaiting.call_id,
          outcome,
        }),
      });
      awaiting = await readStream(next, collected, env);
    }
  } catch {
    // Отмена — не сбой, и объясняться должна по-разному: «Leo недоступен»
    // на нажатие «Стоп» выглядело бы поломкой там, где сработала кнопка.
    if (controller.signal.aborted) {
      dispatch({
        type: "stopped",
        note: locale === "en" ? "Stopped at your request." : "Остановился по вашей просьбе.",
      });
      return;
    }
    const failure: TextBlock = {
      type: "text",
      role: "assistant",
      text:
        locale === "en"
          ? "Leo is unavailable right now. Please try again in a moment."
          : "Leo сейчас недоступен. Попробуйте чуть позже.",
    };
    dispatch({ type: "answered", turn: { id: `err-${Date.now()}`, blocks: [failure] } });
  } finally {
    if (aborter.current === controller) aborter.current = null;
    // Ход кончился — вопрос без ответа снимается. Иначе диалог остался бы
    // висеть над законченной работой, а обещание — неразрешённым навсегда.
    answer(null);
    dispatch({ type: "settled" });
  }
}
