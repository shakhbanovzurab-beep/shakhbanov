import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const pushGtmEvent = vi.fn();

vi.mock("next/navigation", () => ({ usePathname: () => "/blog/ponyatie-vektora" }));
vi.mock("@/features/legal/lib/gtm", () => ({ pushGtmEvent }));

const { LocaleToggle } = await import("./LocaleToggle");

/** Страница объявляет английскую версию так же, как настоящая статья. */
function declareAlternate() {
  document.head.innerHTML =
    '<link rel="alternate" hreflang="ru" href="/blog/ponyatie-vektora">' +
    '<link rel="alternate" hreflang="en" href="/en/blog/what-is-a-vector">';
}

/** Полная загрузка страницы на языке `locale`: шапка монтируется заново. */
function load(locale: "ru" | "en") {
  cleanup();
  return render(
    <StrictMode>
      <LocaleToggle locale={locale} unavailableLabel="Нет перевода" />
    </StrictMode>,
  );
}

describe("LocaleToggle и language_switch", () => {
  beforeEach(() => {
    sessionStorage.clear();
    pushGtmEvent.mockClear();
    declareAlternate();
  });

  afterEach(() => {
    cleanup();
  });

  it("ссылка не меняется: тот же адрес версии, без перехвата навигации", () => {
    load("ru");
    const link = screen.getByRole("link", { name: "EN" });

    expect(link.getAttribute("href")).toBe("/en/blog/what-is-a-vector");
    // Событие не отменяет переход: preventDefault не вызывается.
    expect(fireEvent.click(link)).toBe(true);
  });

  it("RU → EN: одно событие на странице назначения, даже в строгом режиме", () => {
    load("ru");
    fireEvent.click(screen.getByRole("link", { name: "EN" }));
    expect(pushGtmEvent).not.toHaveBeenCalled();

    load("en");
    expect(pushGtmEvent).toHaveBeenCalledOnce();
    expect(pushGtmEvent).toHaveBeenCalledWith({
      event: "language_switch",
      from_language: "ru",
      to_language: "en",
    });

    // Перезагрузка той же страницы — не новое переключение.
    load("en");
    expect(pushGtmEvent).toHaveBeenCalledOnce();
  });

  it("EN → RU передаёт языки в обратную сторону", () => {
    load("en");
    fireEvent.click(screen.getByRole("link", { name: "RU" }));
    load("ru");

    expect(pushGtmEvent).toHaveBeenCalledWith({
      event: "language_switch",
      from_language: "en",
      to_language: "ru",
    });
  });

  it("открытие версии в новой вкладке не считается переключением этой", () => {
    load("ru");
    fireEvent.click(screen.getByRole("link", { name: "EN" }), { ctrlKey: true });
    load("en");

    expect(pushGtmEvent).not.toHaveBeenCalled();
  });

  it("переход, который не дошёл до другого языка, события не даёт", () => {
    load("ru");
    fireEvent.click(screen.getByRole("link", { name: "EN" }));
    load("ru");

    expect(pushGtmEvent).not.toHaveBeenCalled();
  });
});
