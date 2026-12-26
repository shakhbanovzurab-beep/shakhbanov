import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { COMMENTS } from "./account-lists.samples";
import { markup, stubApi } from "./account.samples";

/**
 * Вкладка «Комментарии» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку и ушедшие запросы до разреза компонента, чтобы
 * разрез доказывал своё «ничего не поменялось», а не обещал его. Время
 * форматируется в поясе UTC, иначе снимок зависел бы от машины.
 */

process.env.TZ = "UTC";
const { CommentsTab } = await import("./CommentsTab");

const t = getDictionary("ru");
const ROUTES = {
  "GET /me/comments": COMMENTS,
  "GET /me/comments?status=pending": { items: [COMMENTS.items[1]], next_cursor: null },
  "PATCH /comments/c-1": {},
  "DELETE /comments/c-1": null,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function ready(locale: "ru" | "en" = "ru") {
  const view = render(<CommentsTab locale={locale} />);
  await screen.findByText(COMMENTS.items[0].body_md);
  return view;
}

describe("вкладка комментариев", () => {
  it("показывает ленту со статусами, ссылками и подгрузкой", async () => {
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

  it("правит реплику и перечитывает ленту", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getByRole("button", { name: t.cmtEdit }));
    expect(markup(container)).toMatchSnapshot("поле правки");

    fireEvent.change(screen.getByRole("textbox", { name: t.cmtEdit }), {
      target: { value: "  Исправленный текст  " },
    });
    fireEvent.click(screen.getByRole("button", { name: t.cmtSave }));
    await waitFor(() => expect(calls.filter((call) => call.method === "GET")).toHaveLength(2));
    await screen.findByText(COMMENTS.items[0].body_md);
    expect(markup(container)).toMatchSnapshot("после сохранения");
    expect(calls).toMatchSnapshot();
  });

  it("удаляет только после подтверждения", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getAllByRole("button", { name: t.cmtRemove })[0]);
    expect(markup(container)).toMatchSnapshot("вопрос");

    fireEvent.click(screen.getByRole("button", { name: t.yes }));
    await waitFor(() => expect(calls.some((call) => call.method === "DELETE")).toBe(true));
    expect(markup(container)).toMatchSnapshot("после удаления");
  });

  it("отказывается от удаления по «нет» и отменяет правку", async () => {
    stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getAllByRole("button", { name: t.cmtRemove })[0]);
    fireEvent.click(screen.getByRole("button", { name: t.no }));
    fireEvent.click(screen.getByRole("button", { name: t.cmtEdit }));
    fireEvent.click(screen.getByRole("button", { name: t.cmtCancel }));
    expect(markup(container)).toMatchSnapshot();
  });

  it("фильтрует по состоянию модерации", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getByRole("button", { name: t.cmtPending }));
    // Первая реплика исчезает уже на скелете загрузки; ждать надо результат.
    await waitFor(() => {
      expect(screen.queryByText(COMMENTS.items[0].body_md)).toBeNull();
      expect(screen.getByText(COMMENTS.items[1].body_md)).toBeTruthy();
    });
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("показывает ошибку загрузки и пустую ленту", async () => {
    stubApi({});
    const failed = render(<CommentsTab locale="ru" />);
    await screen.findByRole("button", { name: t.retry });
    expect(markup(failed.container)).toMatchSnapshot("ошибка");
    failed.unmount();

    stubApi({ "GET /me/comments": { items: [], next_cursor: null } });
    const empty = render(<CommentsTab locale="ru" />);
    await screen.findByText(t.cmtEmptyTitle);
    expect(markup(empty.container)).toMatchSnapshot("пусто");
  });
});
