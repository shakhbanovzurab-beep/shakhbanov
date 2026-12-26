import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { markup, stubApi, USER } from "./account.samples";

/**
 * Вкладка «Настройки» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку, оптимистичные переключатели с откатом и
 * ушедшие запросы до разреза компонента. Пояс браузера — UTC: он первым
 * пунктом попадает в список поясов, и снимок зависел бы от машины.
 */

process.env.TZ = "UTC";
const { SettingsTab } = await import("./SettingsTab");

const t = getDictionary("ru");

/** Владелец пользователя — как в оболочке кабинета. */
function Harness({ initial = USER, locale = "ru" }: { initial?: User; locale?: Locale }) {
  const [user, setUser] = useState(initial);
  return <SettingsTab user={user} locale={locale} onChange={setUser} />;
}

/** В jsdom нет `matchMedia`, а тема по умолчанию спрашивает системную. */
beforeEach(() => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    addListener: () => undefined,
    removeListener: () => undefined,
    dispatchEvent: () => false,
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute("data-theme");
});

describe("вкладка настроек", () => {
  it("показывает группы настроек на обоих языках", () => {
    stubApi({});
    const ru = render(<Harness />);
    expect(markup(ru.container)).toMatchSnapshot("ru");
    ru.unmount();
    const en = render(
      <Harness initial={{ ...USER, settings: { ...USER.settings, email_digest: false } }} locale="en" />,
    );
    expect(markup(en.container)).toMatchSnapshot("en, без дайджеста");
  });

  it("сохраняет переключатели и списки сразу", async () => {
    const calls = stubApi({
      "PATCH /me/settings": { ...USER.settings, reply_emails: true, digest_hour: 18 },
    });
    const { container } = render(<Harness />);
    fireEvent.click(screen.getByRole("switch", { name: new RegExp(t.setReplyEmails) }));
    expect(markup(container)).toMatchSnapshot("сразу после нажатия");
    await waitFor(() => expect(calls).toHaveLength(1));

    fireEvent.change(screen.getByLabelText(t.setDigestHour), { target: { value: "18" } });
    fireEvent.change(screen.getByLabelText(t.setDigestDay), { target: { value: "4" } });
    fireEvent.change(screen.getByLabelText(t.setTimezone), { target: { value: "Asia/Dubai" } });
    await waitFor(() => expect(calls).toHaveLength(4));
    expect(markup(container)).toMatchSnapshot("после ответов");
    expect(calls).toMatchSnapshot();
  });

  it("возвращает прежнее значение при отказе", async () => {
    const calls = stubApi({});
    const { container } = render(<Harness />);
    fireEvent.click(screen.getByRole("switch", { name: new RegExp(t.setProfilePublic) }));
    await waitFor(() => expect(calls).toHaveLength(1));
    await waitFor(() =>
      expect(
        screen.getByRole("switch", { name: new RegExp(t.setProfilePublic) }).getAttribute("aria-checked"),
      ).toBe("false"),
    );
    expect(markup(container)).toMatchSnapshot();
  });

  it("сохраняет тему в профиль", async () => {
    const calls = stubApi({ "PATCH /me": { ...USER, theme: "dark" } });
    const { container } = render(<Harness />);
    fireEvent.click(screen.getByRole("radio", { name: t.themeDark }));
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
  });
});
