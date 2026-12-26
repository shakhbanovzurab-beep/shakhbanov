import { act, cleanup, render, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LeoProvider, useLeo } from "./LeoProvider";

/**
 * Состояние Leo и ход агента: характеризационный набор перед разрезом.
 *
 * Журнал снимает состояние диалога после каждого шага и все запросы к API:
 * вопрос, поток с шагами и предпросмотром, команда с квитанцией, вопрос к
 * читателю, остановка, отказ, переспрос и правка. Время зафиксировано —
 * идентификаторы реплик строятся из него.
 */

const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/blog/gradientnyj-spusk",
  useRouter: () => router,
}));

type Leo = ReturnType<typeof useLeo>;
const leo = {} as { current: Leo };

function Probe() {
  const value = useLeo();
  useEffect(() => {
    leo.current = value;
  }, [value]);
  return null;
}

type Call = { path: string; body: unknown; keepalive: boolean };

function sse(events: object[]): string {
  return events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join("");
}

/** Ответы на поток и продолжение — по очереди; `hang` — поток до отмены. */
function stubFetch(streams: (string | "hang" | 500)[]): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (path: string, init: RequestInit) => {
    calls.push({ path, body: JSON.parse(String(init.body)), keepalive: init.keepalive === true });
    if (path.startsWith("/api/v1/leo/cancel")) return Promise.resolve(new Response(null, { status: 202 }));
    const next = streams.shift() ?? 500;
    if (next === 500) return Promise.resolve(new Response("{}", { status: 500 }));
    const body =
      next === "hang"
        ? new ReadableStream<Uint8Array>({
            start(controller) {
              init.signal?.addEventListener("abort", () => controller.error(new DOMException("стоп", "AbortError")));
            },
          })
        : new Response(next).body;
    return Promise.resolve(new Response(body, { status: 200 }));
  });
  return calls;
}

function snap() {
  const { state, question } = leo.current;
  return { ...state, question };
}

async function settle() {
  await waitFor(() => expect(leo.current.state.isThinking).toBe(false));
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-03-01T10:00:00Z"));
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
  router.push.mockClear();
});

describe("состояние Leo", () => {
  it("приветствует, отвечает потоком, выполняет команду и переспрашивает", async () => {
    const calls = stubFetch([
      sse([
        { event: "conversation", conversation_id: "cv-1" },
        { event: "step", text: "Ищу в статье" },
        { event: "delta", text: "Градиент" },
        { event: "preview", blocks: [], tail: "Градиент — это" },
        { event: "command", call_id: "call-1", command: { type: "navigate", route: "/about" } },
      ]),
      sse([
        { event: "block", block: { type: "text", role: "assistant", text: "Готово, вы на странице." } },
        { event: "done", message_id: "m-1" },
      ]),
      sse([{ event: "block", block: { type: "text", role: "assistant", text: "Второй ответ." } }, { event: "done", message_id: "m-2" }]),
      sse([{ event: "block", block: { type: "text", role: "assistant", text: "Ответ на правку." } }, { event: "done", message_id: "m-3" }]),
    ]);
    render(<LeoProvider locale="ru"><Probe /></LeoProvider>);
    const journal = [];
    act(() => leo.current.actions.attach("  Градиент указывает вверх.  "));
    journal.push(snap());
    act(() => leo.current.actions.detach());
    act(() => leo.current.actions.ask("  Что такое градиент?  "));
    journal.push(snap());
    await settle();
    journal.push(snap());
    expect(router.push).toHaveBeenCalledWith("/about");

    const answerId = leo.current.state.turns[leo.current.state.turns.length - 1].id;
    act(() => leo.current.actions.retry(answerId));
    await settle();
    journal.push(snap());
    const userId = leo.current.state.turns[1].id;
    act(() => leo.current.actions.editAsk(userId, "А что такое шаг?"));
    await settle();
    journal.push(snap());
    act(() => leo.current.actions.toggle());
    act(() => leo.current.actions.reset());
    journal.push(snap());
    expect({ journal, calls }).toMatchSnapshot();
  });

  it("спрашивает читателя посреди хода и ждёт ответа", async () => {
    const calls = stubFetch([
      sse([
        { event: "conversation", conversation_id: "cv-2" },
        { event: "command", call_id: "call-9", command: { type: "ask_user", question: "Какой язык?", options: ["Python", "SQL"] } },
      ]),
      sse([{ event: "done", message_id: "m-9" }]),
    ]);
    render(<LeoProvider locale="en"><Probe /></LeoProvider>);
    act(() => leo.current.actions.close());
    act(() => leo.current.actions.ask("Help"));
    await waitFor(() => expect(leo.current.question).not.toBeNull());
    const asked = snap();
    act(() => leo.current.actions.answer("SQL"));
    await settle();
    expect({ asked, done: snap(), calls }).toMatchSnapshot();
  });

  it("останавливается по просьбе и честно говорит об отказе", async () => {
    const calls = stubFetch([sse([{ event: "conversation", conversation_id: "cv-3" }]), "hang", 500]);
    render(<LeoProvider locale="ru"><Probe /></LeoProvider>);
    act(() => leo.current.actions.ask("Первый"));
    await settle();
    act(() => leo.current.actions.ask("Долгий"));
    await waitFor(() => expect(calls).toHaveLength(2));
    act(() => leo.current.actions.stop());
    await settle();
    const stopped = snap();
    act(() => leo.current.actions.ask("Третий"));
    await settle();
    expect({ stopped, failed: snap(), calls }).toMatchSnapshot();
  });
});
