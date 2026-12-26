import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { NOTES } from "./account-lists.samples";
import { markup, stubApi } from "./account.samples";

/**
 * Вкладка «Заметки» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку и ушедшие запросы до разреза компонента. Время
 * форматируется в поясе UTC, иначе снимок зависел бы от машины.
 */

process.env.TZ = "UTC";
const { NotesTab } = await import("./NotesTab");

const t = getDictionary("ru");
const [FIRST, SECOND] = NOTES.items;
const ROUTES = {
  "GET /notes/": NOTES,
  "GET /notes/?q=%D0%BC%D0%B5%D0%B4%D0%B8%D0%B0%D0%BD%D0%B0": { items: [SECOND], next_cursor: null },
  "GET /notes/?q=zzz": { items: [], next_cursor: null },
  "POST /notes/delete": { removed: 2 },
  "PATCH /notes/n-2": { ...SECOND, comment: "Проверить на примере" },
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function ready(locale: "ru" | "en" = "ru") {
  const view = render(<NotesTab locale={locale} />);
  await screen.findByText(FIRST.text);
  return view;
}

describe("вкладка заметок", () => {
  it("показывает заметки с комментариями и источниками", async () => {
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

  it("удаляет выбранные одним запросом", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    for (const box of screen.getAllByRole("checkbox", { name: t.select })) fireEvent.click(box);
    expect(markup(container)).toMatchSnapshot("выбраны");

    fireEvent.click(screen.getByRole("button", { name: t.deleteSelected }));
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    expect(markup(container)).toMatchSnapshot("удалены");
    expect(calls).toMatchSnapshot();
  });

  it("снимает выбор и удаляет одну заметку", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getAllByRole("checkbox", { name: t.select })[0]);
    fireEvent.click(screen.getByRole("button", { name: t.cancel }));
    fireEvent.click(screen.getAllByRole("button", { name: t.delete })[1]);
    await waitFor(() => expect(calls.some((call) => call.method === "POST")).toBe(true));
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });

  it("добавляет комментарий к заметке", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.click(screen.getByRole("button", { name: t.noteAddComment }));
    expect(markup(container)).toMatchSnapshot("поле");

    fireEvent.change(screen.getByRole("textbox", { name: t.noteComment }), {
      target: { value: " Проверить на примере " },
    });
    fireEvent.click(screen.getByRole("button", { name: t.saveBtn }));
    await screen.findByText("Проверить на примере");
    expect(markup(container)).toMatchSnapshot("сохранён");
    expect(calls).toMatchSnapshot();
  });

  it("ищет после паузы во вводе и честно говорит, что не нашёл", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: " медиана " } });
    // Старая заметка исчезает уже на скелете загрузки; ждать надо результат.
    await waitFor(() => {
      expect(screen.queryByText(FIRST.text)).toBeNull();
      expect(screen.getByText(SECOND.text)).toBeTruthy();
    });
    expect(markup(container)).toMatchSnapshot("найдено");

    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "zzz" } });
    await screen.findByText(t.nothingFoundTitle);
    expect(markup(container)).toMatchSnapshot("пусто");
    expect(calls).toMatchSnapshot();
  });

  it("показывает ошибку загрузки и пустой раздел", async () => {
    stubApi({});
    const failed = render(<NotesTab locale="ru" />);
    await screen.findByRole("button", { name: t.retry });
    expect(markup(failed.container)).toMatchSnapshot("ошибка");
    failed.unmount();

    stubApi({ "GET /notes/": { items: [], next_cursor: null } });
    const empty = render(<NotesTab locale="ru" />);
    await screen.findByText(t.notesEmptyTitle);
    expect(markup(empty.container)).toMatchSnapshot("пусто");
  });
});
