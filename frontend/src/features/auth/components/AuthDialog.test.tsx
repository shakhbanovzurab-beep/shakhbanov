import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { polyfillDialog } from "./auth.samples";
import { AUTH_TITLE_ID, AuthDialog } from "./AuthDialog";
import { ResendCode } from "./ResendCode";

/**
 * Окно входа: модальность, подпись, фокус, закрытие — и видео, которое
 * телефон не скачивает вовсе.
 */

const t = getDictionary("ru");

/** Подменяет медиазапросы: `wide` — широкий экран, `calm` — просьба убрать движение. */
function media({ wide, calm }: { wide: boolean; calm: boolean }) {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("min-width") ? wide : calm,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
  }));
}

function open(onClose = vi.fn()) {
  const opener = document.createElement("button");
  document.body.append(opener);
  opener.focus();
  const view = render(
    <AuthDialog locale="ru" onClose={onClose}>
      <h2 id={AUTH_TITLE_ID}>Вход</h2>
      <input aria-label="Почта" data-autofocus />
    </AuthDialog>,
  );
  return { ...view, opener, onClose, dialog: screen.getByRole("dialog") };
}

beforeAll(polyfillDialog);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("окно входа", () => {
  it("открыто модально, подписано заголовком шага и ставит курсор в поле", () => {
    media({ wide: false, calm: false });
    const { dialog } = open();
    expect(dialog.hasAttribute("open")).toBe(true);
    expect(dialog.getAttribute("aria-labelledby")).toBe(AUTH_TITLE_ID);
    expect(screen.getByRole("dialog", { name: "Вход" })).toBe(dialog);
    expect(document.activeElement).toBe(screen.getByLabelText("Почта"));
  });

  it("закрывается по Esc и крестиком, а фокус возвращает туда, откуда открыли", () => {
    media({ wide: false, calm: false });
    const { dialog, onClose, opener, unmount } = open();
    const cancel = new Event("cancel", { cancelable: true });
    fireEvent(dialog, cancel);
    expect(cancel.defaultPrevented).toBe(true);
    expect(onClose).toHaveBeenCalledTimes(1);

    const [backdrop, cross] = screen.getAllByRole("button", { name: t.close });
    fireEvent.click(cross);
    fireEvent.click(backdrop);
    expect(onClose).toHaveBeenCalledTimes(3);
    expect(backdrop.tabIndex).toBe(-1);

    unmount();
    expect(document.activeElement).toBe(opener);
  });

  it("на узком экране видео нет вовсе — ни элемента, ни скачивания", () => {
    media({ wide: false, calm: false });
    const { container } = open();
    expect(container.querySelector("video")).toBeNull();
  });

  it("на широком экране видео декоративное, беззвучное и без своих кнопок", () => {
    media({ wide: true, calm: false });
    const { container } = open();
    const video = container.querySelector("video");
    expect(video).not.toBeNull();
    expect(video?.getAttribute("aria-hidden")).toBe("true");
    expect(video?.muted).toBe(true);
    expect(video?.hasAttribute("playsinline")).toBe(true);
    expect(video?.getAttribute("poster")).toBe("/media/auth/mountain-poster.webp");
    // У видео нет своих кнопок: панель с ним — только картинка.
    expect(video?.parentElement?.querySelector("button")).toBeNull();
  });

  it("при просьбе убрать движение остаётся только кадр-постер", () => {
    media({ wide: true, calm: true });
    const { container } = open();
    expect(container.querySelector("video")).toBeNull();
  });
});

describe("повторная отправка кода", () => {
  it("ждёт минуту и только потом отправляет письмо снова", async () => {
    vi.useFakeTimers();
    const onResend = vi.fn(() => Promise.resolve());
    render(<ResendCode locale="ru" captchaSiteKey="" onResend={onResend} />);
    expect(screen.getByText(t.codeResendIn.replace("{seconds}", "60"))).toBeTruthy();
    expect(screen.queryByRole("button", { name: t.codeResend })).toBeNull();

    for (let second = 0; second < 60; second += 1) {
      act(() => {
        vi.advanceTimersByTime(1000);
      });
    }
    fireEvent.click(screen.getByRole("button", { name: t.codeResend }));
    await act(async () => {
      await Promise.resolve();
    });
    expect(onResend).toHaveBeenCalledWith("");
    expect(screen.getByRole("status").textContent).toBe(t.codeResent);
    expect(screen.getByText(t.codeResendIn.replace("{seconds}", "60"))).toBeTruthy();
  });
});
