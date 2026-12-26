import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TrackerConfig } from "../lib/trackers";

const STORAGE_KEY = "shk-consent.v2";
const METRIKA: TrackerConfig = { metrika: "93446030" };
const GTM: TrackerConfig = { gtm: "GTM-TEST123" };

vi.mock("next/navigation", () => ({ usePathname: () => "/blog" }));

/**
 * Хранилище выбора кэширует запись на модуль, поэтому компоненты
 * импортируются заново в каждом тесте — иначе второй тест увидел бы ответ
 * первого.
 */
async function mount(config: TrackerConfig) {
  vi.resetModules();
  const { ConsentProvider } = await import("./ConsentProvider");
  const { CookieConsent } = await import("./CookieConsent");
  const { ConsentSettingsButton } = await import("./ConsentSettingsButton");
  render(
    <ConsentProvider config={config}>
      <CookieConsent locale="ru" />
      {/* Кнопка подвала: окно настроек открывается и после ответа. */}
      <ConsentSettingsButton label="Настройки cookie" />
    </ConsentProvider>,
  );
}

function metrikaScript() {
  return document.querySelector('script[src="https://mc.yandex.ru/metrika/tag.js"]');
}

function gtmScript() {
  return document.querySelector('script[src^="https://www.googletagmanager.com/gtm.js"]');
}

/** Записи dataLayer: команды gtag приходят объектом arguments, сообщения — объектом. */
function dataLayerEntries(): unknown[] {
  return (window.dataLayer ?? []).map((entry) =>
    Object.prototype.toString.call(entry) === "[object Arguments]" ? Array.from(entry as ArrayLike<unknown>) : entry,
  );
}

describe("CookieConsent", () => {
  beforeEach(() => {
    localStorage.clear();
    document.head.innerHTML = "";
    delete window.ym;
    delete window.dataLayer;
    // jsdom не умеет модальных окон: окно настроек открывается заглушкой.
    HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) {
      this.open = true;
    };
    HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) {
      this.open = false;
    };
  });

  afterEach(() => {
    cleanup();
  });

  it("без сторонних сервисов спрашивает о собственной статистике и не называет Метрику", async () => {
    await mount({});

    expect(screen.getByRole("button", { name: "Отклонить" })).toBeDefined();
    expect(screen.queryByText(/Метрик/)).toBeNull();
  });

  it("события чтения без согласия не уходят, с согласием — уходят", async () => {
    const fetchMock = vi.fn(() => Promise.resolve(new Response(null)));
    vi.stubGlobal("fetch", fetchMock);
    await mount({});
    const { trackEvent } = await import("@/features/analytics/lib/track");

    await trackEvent({ event_type: "post_view", post_id: "p" });
    expect(fetchMock).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Принять" }));
    await trackEvent({ event_type: "post_view", post_id: "p" });
    expect(fetchMock).toHaveBeenCalledOnce();
    vi.unstubAllGlobals();
  });

  it("со счётчиком спрашивает согласие и до ответа ничего не грузит", async () => {
    await mount(METRIKA);

    expect(screen.getByRole("button", { name: "Принять" })).toBeDefined();
    expect(screen.getByRole("button", { name: "Отклонить" })).toBeDefined();
    expect(metrikaScript()).toBeNull();
  });

  it("отказ записывается и счётчик не загружается", async () => {
    await mount(METRIKA);
    await userEvent.click(screen.getByRole("button", { name: "Отклонить" }));

    const record = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    expect(record.asked).toEqual(["analytics"]);
    expect(record.granted).toEqual([]);
    expect(metrikaScript()).toBeNull();
    expect(screen.queryByRole("region", { name: "Согласие на cookie" })).toBeNull();
  });

  it("согласие загружает Метрику без вебвизора", async () => {
    await mount(METRIKA);
    await userEvent.click(screen.getByRole("button", { name: "Принять" }));

    expect(metrikaScript()).not.toBeNull();
    const init = window.ym?.a?.find((call) => call[1] === "init");
    expect(init?.[0]).toBe(93446030);
    expect(init?.[2]).toMatchObject({ webvisor: false });
  });

  it("ответ по прежней редакции формы не считается ответом", async () => {
    localStorage.setItem(
      "shk-consent.v1",
      JSON.stringify({ version: 1, asked: ["analytics"], granted: ["analytics"], at: "2026-10-08" }),
    );
    await mount(GTM);

    expect(screen.getByRole("button", { name: "Отклонить" })).toBeDefined();
  });

  it("РСЯ не добавляет вопроса о рекламе", async () => {
    await mount({ rsya: "R-A-1-1" });
    await userEvent.click(screen.getByRole("button", { name: "Отклонить" }));

    const record = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    expect(record.asked).toEqual(["analytics"]);
    expect(screen.queryByText(/Реклам/)).toBeNull();
  });

  it("с GTM плашка не перечисляет получателей и до ответа ничего не грузит", async () => {
    await mount(GTM);

    // Получатели названы в окне настроек и в политике, а не в плашке.
    expect(screen.queryByText(/Google LLC/)).toBeNull();
    expect(screen.getByText("Решение можно изменить в подвале.", { exact: false })).toBeDefined();
    expect(gtmScript()).toBeNull();
    expect(window.dataLayer).toBeUndefined();
  });

  it("согласие грузит GTM после режима согласия, события — после gtm.js", async () => {
    await mount(GTM);
    const { pushGtmEvent } = await import("../lib/gtm");
    pushGtmEvent({ event: "language_switch", from_language: "ru", to_language: "en" });
    expect(window.dataLayer).toBeUndefined();

    await userEvent.click(screen.getByRole("button", { name: "Принять" }));

    expect(gtmScript()?.getAttribute("src")).toBe("https://www.googletagmanager.com/gtm.js?id=GTM-TEST123");
    const entries = dataLayerEntries();
    expect(entries[0]).toEqual([
      "consent",
      "default",
      { analytics_storage: "granted", ad_storage: "denied", ad_user_data: "denied", ad_personalization: "denied" },
    ]);
    const start = entries.findIndex((entry) => (entry as { event?: string }).event === "gtm.js");
    const change = entries.findIndex((entry) => (entry as { event?: string }).event === "language_switch");
    expect(start).toBeGreaterThan(0);
    expect(change).toBeGreaterThan(start);
    expect(entries[change]).toEqual({ event: "language_switch", from_language: "ru", to_language: "en" });
  });

  it("отказ не грузит GTM и не создаёт dataLayer", async () => {
    await mount(GTM);
    await userEvent.click(screen.getByRole("button", { name: "Отклонить" }));

    expect(gtmScript()).toBeNull();
    expect(window.dataLayer).toBeUndefined();
  });

  it("до ответа «Статистика и рекомендации» отмечена, но согласием становится только сохранение", async () => {
    await mount(METRIKA);
    await userEvent.click(screen.getByRole("button", { name: "Настроить" }));

    const analytics = screen.getByRole("checkbox", { name: /Статистика и рекомендации/ });
    expect((analytics as HTMLInputElement).checked).toBe(true);
    // Открытое окно ничего не разрешает и не грузит.
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
    expect(metrikaScript()).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Сохранить выбор" }));
    expect(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}").granted).toEqual(["analytics"]);
  });

  it("после отказа окно показывает отказ, а не отметку по умолчанию", async () => {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ version: 2, asked: ["analytics"], granted: [], at: "2026-10-09" }),
    );
    await mount(METRIKA);
    await userEvent.click(screen.getByRole("button", { name: "Настройки cookie" }));

    const analytics = screen.getByRole("checkbox", { name: /Статистика и рекомендации/ });
    expect((analytics as HTMLInputElement).checked).toBe(false);
  });
});
