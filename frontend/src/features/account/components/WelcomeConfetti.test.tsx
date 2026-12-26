import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { rememberWelcome, takeWelcome } from "@/features/auth/lib/welcome";

/**
 * Приветствие после регистрации: один раз, по метке, без движения для тех,
 * кто его отключил. Модуль перезагружается в каждом тесте: метка читается
 * один раз на загрузку страницы и живёт в его памяти.
 */

const burst = vi.hoisted(() => vi.fn(() => () => undefined));
vi.mock("@/features/account/lib/confetti", () => ({ burst }));
const notify = vi.hoisted(() => vi.fn());
vi.mock("@/shared/ui/Toaster", () => ({ useToast: () => notify }));

function calm(value: boolean) {
  vi.stubGlobal("matchMedia", () => ({ matches: value }));
}

async function mount() {
  vi.resetModules();
  const { WelcomeConfetti } = await import("./WelcomeConfetti");
  render(<WelcomeConfetti message="Добро пожаловать" />);
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  burst.mockClear();
  notify.mockClear();
  window.localStorage.clear();
});

describe("приветствие нового читателя", () => {
  it("без метки ничего не делает", async () => {
    calm(false);
    await mount();
    expect(burst).not.toHaveBeenCalled();
    expect(notify).not.toHaveBeenCalled();
  });

  it("с меткой — уведомление и залп, и только один раз", async () => {
    calm(false);
    rememberWelcome();
    await mount();
    expect(notify).toHaveBeenCalledWith("Добро пожаловать");
    expect(burst).toHaveBeenCalledTimes(1);
    expect(takeWelcome()).toBe(false);

    cleanup();
    await mount();
    expect(burst).toHaveBeenCalledTimes(1);
  });

  it("без движения — только уведомление", async () => {
    calm(true);
    rememberWelcome();
    await mount();
    expect(notify).toHaveBeenCalledTimes(1);
    expect(burst).not.toHaveBeenCalled();
  });

  it("закрытое хранилище не ломает ни вход, ни кабинет", async () => {
    calm(false);
    const denied = () => {
      throw new DOMException("denied", "SecurityError");
    };
    const spies = [
      vi.spyOn(Storage.prototype, "getItem").mockImplementation(denied),
      vi.spyOn(Storage.prototype, "setItem").mockImplementation(denied),
    ];
    expect(() => rememberWelcome()).not.toThrow();
    await mount();
    expect(burst).not.toHaveBeenCalled();
    for (const spy of spies) spy.mockRestore();
  });
});
