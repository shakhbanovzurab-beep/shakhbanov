import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { LINKS, markup, PROVIDERS, SESSIONS, stubApi, USER } from "./account.samples";

/**
 * Вкладка «Безопасность» как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку, завершение сессий и ушедшие запросы. Смены
 * пароля и настройки второго фактора во вкладке нет: вход только по коду. Время форматируется в поясе UTC, иначе
 * снимок зависел бы от машины.
 */

process.env.TZ = "UTC";
const { SecurityTab } = await import("./SecurityTab");

const t = getDictionary("ru");
const ROUTES = {
  "GET /auth/sessions": SESSIONS,
  "GET /auth/oauth": PROVIDERS,
  "GET /auth/oauth/linked": LINKS,
  "DELETE /auth/sessions/s-2": {},
  "POST /auth/sessions/revoke-others": {},
};

function Harness({ initial = USER, locale = "ru" }: { initial?: User; locale?: Locale }) {
  return <SecurityTab user={initial} locale={locale} />;
}

async function ready(initial: User = USER, locale: Locale = "ru") {
  const view = render(<Harness initial={initial} locale={locale} />);
  await screen.findByText(SESSIONS[1].browser, { exact: false });
  return view;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("вкладка безопасности", () => {
  it("показывает способ входа, сервисы и сессии — без пароля и второго фактора", async () => {
    const calls = stubApi(ROUTES);
    const { container } = await ready();
    expect(markup(container)).toMatchSnapshot();
    expect(calls).toMatchSnapshot();
    expect(screen.getByText(t.secSignInCode)).toBeTruthy();
    expect(container.querySelector("input[type=password]")).toBeNull();
    expect(calls.some((call) => call.path.startsWith("/auth/2fa"))).toBe(false);
  });

  it("одинакова у аккаунта с паролем и без, по-английски", async () => {
    stubApi(ROUTES);
    const { container } = await ready({ ...USER, has_password: false }, "en");
    expect(markup(container)).toMatchSnapshot();
    expect(screen.getByText(getDictionary("en").secSignInCode)).toBeTruthy();
  });

  it("завершает чужую сессию и все остальные", async () => {
    const calls = stubApi(ROUTES);
    await ready();
    fireEvent.click(screen.getByRole("button", { name: t.secEndSession }));
    await waitFor(() => expect(calls.filter((call) => call.path === "/auth/sessions")).toHaveLength(2));
    await screen.findByText(SESSIONS[1].browser, { exact: false });

    fireEvent.click(screen.getByRole("button", { name: t.secEndOthers }));
    await waitFor(() => expect(calls.filter((call) => call.path === "/auth/sessions")).toHaveLength(3));
    expect(calls).toMatchSnapshot();
  });

  it("переживает отказ сервисов входа и показывает отказ сессий", async () => {
    stubApi(Object.fromEntries(Object.entries(ROUTES).filter(([key]) => key !== "GET /auth/oauth")));
    const { container, unmount } = await ready();
    expect(markup(container)).toMatchSnapshot("без сервисов");
    unmount();

    stubApi({});
    const failed = render(<Harness />);
    await screen.findByRole("button", { name: t.retry });
    expect(markup(failed.container)).toMatchSnapshot("отказ");
  });
});
