import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ReactionBar } from "./ReactionBar";

/**
 * Реакции под статьёй как их видит читатель: характеризационный набор.
 *
 * Снимки фиксируют фишки, палитру и ушедшие запросы до разреза компонента.
 */

const router = vi.hoisted(() => ({ push: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

const LABELS = { title: "Реакции", pick: "Выберите", add: "Добавить реакцию" };
const INITIAL = { counts: { "🔥": 3, "🚀": 2, "👀": 0 }, mine: ["🔥"] };

type Call = { path: string; body: unknown };

function stubFetch(): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body ?? "null")) as { emoji: string };
    calls.push({ path: String(input), body });
    return Promise.resolve(
      Response.json({ counts: { "🔥": 3, "🚀": 2, [body.emoji]: 1 }, my_reactions: ["🔥", body.emoji] }),
    );
  });
  return calls;
}

function show(isAuthenticated: boolean) {
  return render(<ReactionBar postId="p-1" initial={INITIAL} labels={LABELS} isAuthenticated={isAuthenticated} loginHref="/auth?next=%2Fblog%2Fx" />);
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  router.push.mockClear();
});

describe("реакции", () => {
  it("рисует фишки и открывает палитру, закрывает по Escape", () => {
    stubFetch();
    const { container } = show(true);
    expect(container.innerHTML).toMatchSnapshot("фишки");
    fireEvent.click(screen.getByRole("button", { name: LABELS.add }));
    expect(container.innerHTML).toMatchSnapshot("палитра");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText(LABELS.pick)).toBeNull();
  });

  it("ставит реакцию из палитры и снимает свою", async () => {
    const calls = stubFetch();
    const { container } = show(true);
    fireEvent.click(screen.getByRole("button", { name: LABELS.add }));
    fireEvent.click(screen.getAllByRole("button", { name: "🧠" })[0]);
    await waitFor(() => expect(screen.getAllByRole("button", { name: "🧠" })).toHaveLength(1));
    await waitFor(() => expect(calls).toHaveLength(1));
    fireEvent.click(screen.getByRole("button", { name: "🔥" }));
    const clicked = performance.now();
    await waitFor(() => expect(calls).toHaveLength(2));
    // Нажатая фишка подпрыгивает 400 мс; снимок — после анимации. Ждём именно
    // последнюю: таймер первой гасит подпрыгивание раньше, и без отсчёта от
    // второго нажатия её таймер срабатывал уже после конца теста.
    await waitFor(
      () => {
        expect(performance.now() - clicked).toBeGreaterThan(450);
        expect(container.innerHTML).not.toContain("pop");
      },
      { timeout: 2000 },
    );
    expect(container.innerHTML).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("гостя уводит на вход с возвратом", () => {
    const calls = stubFetch();
    show(false);
    fireEvent.click(screen.getByRole("button", { name: "🔥" }));
    expect(router.push).toHaveBeenCalledWith("/auth?next=%2Fblog%2Fx");
    expect(calls).toHaveLength(0);
  });
});
