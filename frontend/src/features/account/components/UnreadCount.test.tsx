import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

/**
 * Счётчик в меню кабинета — тот же живой источник, что и круг в шапке.
 *
 * Хранилище подменено: настоящее открывает поток к серверу, а здесь важно
 * только то, что пункт меню показывает число и следит за его сменой.
 */

const store = vi.hoisted(() => {
  let value = 0;
  const listeners = new Set<() => void>();
  return {
    set(next: number) {
      value = next;
      for (const listener of listeners) listener();
    },
    subscribeUnread(listener: () => void) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    readUnread: () => value,
    serverUnread: () => 0,
  };
});

vi.mock("@/features/notifications/lib/unread-store", () => ({
  subscribeUnread: store.subscribeUnread,
  readUnread: store.readUnread,
  serverUnread: store.serverUnread,
}));

const { UnreadCount } = await import("./UnreadCount");

afterEach(() => {
  cleanup();
  store.set(0);
});

describe("счётчик непрочитанного в меню кабинета", () => {
  it("молчит, пока непрочитанного нет", () => {
    const { container } = render(<UnreadCount />);

    expect(container.innerHTML).toBe("");
  });

  it("показывает число и следит за ним", () => {
    store.set(1);
    const { container } = render(<UnreadCount />);

    expect(container.textContent).toBe("1");

    act(() => store.set(3));
    expect(container.textContent).toBe("3");

    act(() => store.set(0));
    expect(container.innerHTML).toBe("");
  });

  it("большое число сворачивает в «99+»", () => {
    store.set(120);
    const { container } = render(<UnreadCount />);

    expect(container.textContent).toBe("99+");
  });
});
