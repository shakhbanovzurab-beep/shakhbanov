import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const SCRIPT_ID = "cf-turnstile";

type Rendered = { sitekey: string; action: string; callback: (token: string) => void };

/** Поддельный API Cloudflare: запоминает, с чем его звали. */
function fakeApi() {
  const calls: Rendered[] = [];
  return {
    calls,
    api: {
      render: (_node: HTMLElement, options: Rendered) => {
        calls.push(options);
        return "widget-1";
      },
      remove: () => undefined,
      reset: () => undefined,
    },
  };
}

/**
 * Модуль держит обещание загрузки в себе — одно на страницу. Из-за него
 * компонент нельзя импортировать один раз на весь файл: второй тест
 * присоединился бы к попытке первого.
 */
async function mount(onToken: (token: string) => void = () => undefined) {
  vi.resetModules();
  const { TurnstileWidget } = await import("./TurnstileWidget");
  render(
    <TurnstileWidget
      siteKey="0xTEST"
      action="auth"
      locale="ru"
      onToken={onToken}
      resetKey={0}
    />,
  );
}

/** Скрипт Cloudflare в jsdom не грузится — событие подаём руками. */
async function scriptEvent(type: "load" | "error") {
  const script = await waitFor(() => {
    const found = document.getElementById(SCRIPT_ID);
    expect(found).not.toBeNull();
    return found as HTMLScriptElement;
  });
  await act(async () => {
    script.dispatchEvent(new Event(type));
  });
}

describe("TurnstileWidget", () => {
  beforeEach(() => {
    delete window.turnstile;
    delete window.onTurnstileReady;
    document.getElementById(SCRIPT_ID)?.remove();
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
  });

  it("отрисовывает виджет, когда скрипт уже загружен", async () => {
    const { api, calls } = fakeApi();
    window.turnstile = api;

    await mount();

    await waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].sitekey).toBe("0xTEST");
    expect(calls[0].action).toBe("auth");
    // Подпись уходит, как только виджет на месте: место занимает он сам.
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("отдаёт наверх токен, выданный виджетом", async () => {
    const { api, calls } = fakeApi();
    window.turnstile = api;
    const onToken = vi.fn();

    await mount(onToken);

    await waitFor(() => expect(calls).toHaveLength(1));
    act(() => calls[0].callback("token-42"));
    expect(onToken).toHaveBeenCalledWith("token-42");
  });

  it("объясняет отказ и предлагает повтор, когда скрипт не приехал", async () => {
    await mount();

    await scriptEvent("error");

    expect(await screen.findByRole("status")).toHaveProperty("textContent");
    expect(screen.getByRole("status").textContent).toContain("не загрузилась");
    expect(screen.getByRole("button", { name: "Повторить" })).toBeDefined();
  });

  it("не ждёт вечно: молчание Cloudflare заканчивается отказом", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    await mount();
    await waitFor(() => expect(document.getElementById(SCRIPT_ID)).not.toBeNull());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(screen.getByRole("status").textContent).toContain("не загрузилась");
  });

  it("по кнопке повтора вставляет скрипт заново", async () => {
    const user = userEvent.setup();
    await mount();
    await scriptEvent("error");

    // Проигравший тег снят: браузер не грузит его повторно, и оставленный
    // в разметке он съедал бы каждую следующую попытку.
    expect(document.getElementById(SCRIPT_ID)).toBeNull();

    await user.click(screen.getByRole("button", { name: "Повторить" }));

    await waitFor(() => expect(document.getElementById(SCRIPT_ID)).not.toBeNull());
    expect(screen.getByRole("status").textContent).toContain("Загружается");
  });

  it("исключение из render не оставляет читателя перед пустотой", async () => {
    window.turnstile = {
      render: () => {
        throw new Error("invalid sitekey");
      },
      remove: () => undefined,
      reset: () => undefined,
    };

    await mount();

    expect((await screen.findByRole("status")).textContent).toContain("не загрузилась");
  });
});
