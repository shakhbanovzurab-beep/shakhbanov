import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { NOTIFICATIONS } from "./account-lists.samples";
import { markup, stubApi } from "./account.samples";

/**
 * Вкладка «Уведомления» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку и ушедшие запросы до разреза компонента. Время
 * форматируется в поясе UTC, иначе снимок зависел бы от машины.
 */

process.env.TZ = "UTC";
const { NotificationsTab } = await import("./NotificationsTab");

const t = getDictionary("ru");
const [UNREAD, READ] = NOTIFICATIONS.items;
const ROUTES = {
  "GET /notifications/": NOTIFICATIONS,
  "GET /notifications/?unread=true": { items: [UNREAD], next_cursor: null },
  "POST /notifications/read": { unread: 0 },
  "POST /notifications/read-all": { unread: 0 },
  "POST /notifications/remove": { unread: 1 },
  "DELETE /notifications/read": null,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function ready(locale: "ru" | "en" = "ru") {
  const view = render(<NotificationsTab locale={locale} />);
  await screen.findByText(UNREAD.title);
  return view;
}

describe("вкладка уведомлений", () => {
  it("показывает ленту с непрочитанным, группами и переходом", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("говорит по-английски", async () => {
    stubApi(ROUTES);
    const { container } = await ready("en");
    expect(markup(container)).toMatchSnapshot();
  });

  it("отмечает прочитанным одно и все сразу", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getByRole("button", { name: t.notifMarkRead }));
    await waitFor(() => expect(calls.some((call) => call.path === "/notifications/read")).toBe(true));
    expect(markup(container)).toMatchSnapshot("одно");

    fireEvent.click(screen.getByRole("button", { name: t.markAllRead }));
    expect(markup(container)).toMatchSnapshot("все");
    expect(calls).toMatchSnapshot();
  });

  it("удаляет строку целой группой и чистит прочитанное", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getAllByRole("button", { name: t.delete })[1]);
    await waitFor(() => expect(calls.some((call) => call.path === "/notifications/remove")).toBe(true));
    expect(markup(container)).toMatchSnapshot("удалена");

    fireEvent.click(screen.getByRole("button", { name: t.notifClearRead }));
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    expect(markup(container)).toMatchSnapshot("очищено");
    expect(calls).toMatchSnapshot();
  });

  it("фильтрует непрочитанное", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getByRole("button", { name: t.filterUnread }));
    await waitFor(() => expect(screen.queryByText(READ.title)).toBeNull());
    await screen.findByText(UNREAD.title);
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("показывает ошибку загрузки и пустые ленты", async () => {
    stubApi({});
    const failed = render(<NotificationsTab locale="ru" />);
    await screen.findByRole("button", { name: t.retry });
    expect(markup(failed.container)).toMatchSnapshot("ошибка");
    failed.unmount();

    stubApi({ "GET /notifications/": { items: [], next_cursor: null } });
    const empty = render(<NotificationsTab locale="ru" />);
    await screen.findByText(t.notifEmptyTitle);
    expect(markup(empty.container)).toMatchSnapshot("пусто");
  });
});
