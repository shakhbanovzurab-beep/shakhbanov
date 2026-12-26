import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { markup, stubApi, USER } from "./account.samples";

/**
 * Вкладка «Профиль» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку формы, её проверки и ушедшие запросы до разреза
 * компонента. Время форматируется в поясе UTC, иначе снимок зависел бы от
 * машины.
 */

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
}));

process.env.TZ = "UTC";
const { ProfileTab } = await import("./ProfileTab");

const t = getDictionary("ru");
const SAVED: User = {
  ...USER,
  display_name: "Анна Иванова",
  bio: null,
  links: { github: "https://github.com/anna", x: "https://x.com/anna" },
  updated_at: "2026-03-05T10:00:00Z",
};

/** Владелец пользователя — как в оболочке кабинета: сохранение отдаёт запись наверх. */
function Harness({ locale = "ru" }: { locale?: Locale }) {
  const [user, setUser] = useState(USER);
  return <ProfileTab user={user} locale={locale} onChange={setUser} />;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("вкладка профиля", () => {
  it("показывает профиль на обоих языках", () => {
    stubApi({});
    const ru = render(<Harness />);
    expect(markup(ru.container)).toMatchSnapshot("ru");
    ru.unmount();
    const en = render(<Harness locale="en" />);
    expect(markup(en.container)).toMatchSnapshot("en");
  });

  it("не пускает короткое имя и длинное описание", () => {
    stubApi({});
    const { container } = render(<Harness />);
    fireEvent.change(screen.getByLabelText(t.name), { target: { value: " А " } });
    fireEvent.change(screen.getByLabelText(t.about, { exact: false }), {
      target: { value: "б".repeat(501) },
    });
    expect(markup(container)).toMatchSnapshot();
  });

  it("сохраняет имя, описание и ссылки одной правкой", async () => {
    const calls = stubApi({ "PATCH /me": SAVED });
    const { container } = render(<Harness />);
    fireEvent.change(screen.getByLabelText(t.name), { target: { value: "  Анна Иванова " } });
    fireEvent.change(screen.getByLabelText(t.about, { exact: false }), { target: { value: "  " } });
    const links = container.querySelectorAll<HTMLInputElement>("fieldset input");
    fireEvent.change(links[0], { target: { value: "" } });
    fireEvent.change(links[links.length - 1], { target: { value: "@anna" } });
    expect(markup(container)).toMatchSnapshot("правка");

    fireEvent.click(screen.getByRole("button", { name: t.saveBtn }));
    await waitFor(() => expect(screen.getByLabelText(t.name)).toHaveProperty("value", "Анна Иванова"));
    await screen.findByRole("button", { name: t.saveBtn });
    expect(markup(container)).toMatchSnapshot("сохранено");
    expect(calls).toMatchSnapshot();
  });

  it("отменяет правку и показывает отказ сервера", async () => {
    stubApi({});
    const { container } = render(<Harness />);
    fireEvent.change(screen.getByLabelText(t.name), { target: { value: "Другое имя" } });
    fireEvent.click(screen.getByRole("button", { name: t.cancel }));
    expect(markup(container)).toMatchSnapshot("отменено");

    fireEvent.change(screen.getByLabelText(t.name), { target: { value: "Другое имя" } });
    fireEvent.click(screen.getByRole("button", { name: t.saveBtn }));
    await screen.findByText(/нет образца/);
    expect(markup(container)).toMatchSnapshot("отказ");
  });
});
