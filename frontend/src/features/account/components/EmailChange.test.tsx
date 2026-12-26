import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { markup, PENDING_USER, stubApi, USER } from "./account.samples";

/**
 * Смена почты как её видит читатель: характеризационный набор.
 *
 * Снимки фиксируют разметку каждого шага и ушедшие запросы до разреза
 * компонента. Время форматируется в поясе UTC, иначе снимок зависел бы от
 * машины.
 */

process.env.TZ = "UTC";
const { EmailChange } = await import("./EmailChange");

const t = getDictionary("ru");
const ROUTES = {
  "POST /me/email": PENDING_USER.pending_email,
  "POST /me/confirm-code": { status: "sent" },
  "POST /me/email/resend": { ...PENDING_USER.pending_email, sends_left: 1 },
  "POST /me/email/confirm": { ...USER, email: "new@example.com" },
  "DELETE /me/email": null,
};

/** Владелец пользователя — как в профиле: смена почты отдаёт новую запись наверх. */
function Harness({ initial, locale = "ru" }: { initial: User; locale?: Locale }) {
  const [user, setUser] = useState(initial);
  return <EmailChange user={user} locale={locale} onChange={setUser} />;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("смена почты", () => {
  it("в покое показывает адрес и кнопку смены на обоих языках", () => {
    stubApi(ROUTES);
    const ru = render(<Harness initial={USER} />);
    expect(markup(ru.container)).toMatchSnapshot("ru");
    ru.unmount();
    const en = render(<Harness initial={{ ...USER, email_verified: false }} locale="en" />);
    expect(markup(en.container)).toMatchSnapshot("en, не подтверждён");
  });

  it("просит код на прежний адрес у любого аккаунта, даже с паролем", async () => {
    const calls = stubApi(ROUTES);
    const { container } = render(<Harness initial={USER} />);
    expect(USER.has_password).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: t.emailChangeAction }));
    expect(markup(container)).toMatchSnapshot("до кода");

    fireEvent.click(screen.getByRole("button", { name: t.emailSendOwnCode }));
    await screen.findByLabelText(t.emailOwnCode);
    expect(markup(container)).toMatchSnapshot("код отправлен");

    fireEvent.change(screen.getByLabelText(t.emailNew), { target: { value: "new@example.com" } });
    fireEvent.change(screen.getByLabelText(t.emailOwnCode), { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: t.emailStart }));
    await screen.findByRole("button", { name: t.emailConfirm });
    expect(markup(container)).toMatchSnapshot("ожидание кода");
    expect(container.querySelector("input[type=password]")).toBeNull();

    fireEvent.change(screen.getByLabelText(t.emailCode), { target: { value: " 123456 " } });
    fireEvent.click(screen.getByRole("button", { name: t.emailConfirm }));
    await screen.findByText("new@example.com");
    expect(markup(container)).toMatchSnapshot("сменена");
    expect(calls).toMatchSnapshot();
  });

  it("в ожидании шлёт код заново и отменяет смену", async () => {
    const calls = stubApi(ROUTES);
    const { container } = render(<Harness initial={PENDING_USER} />);
    expect(markup(container)).toMatchSnapshot("ожидание");

    fireEvent.click(screen.getByRole("button", { name: t.emailResend }));
    await waitFor(() => expect(calls).toHaveLength(1));
    await screen.findByRole("button", { name: t.emailResend });
    fireEvent.click(screen.getByRole("button", { name: t.emailCancel }));
    await screen.findByRole("button", { name: t.emailChangeAction });
    expect(markup(container)).toMatchSnapshot("отменена");
    expect(calls).toMatchSnapshot();
  });

  it("показывает отказ сервера и закрывает форму по «отмене»", async () => {
    stubApi({});
    const { container } = render(<Harness initial={USER} />);
    fireEvent.click(screen.getByRole("button", { name: t.emailChangeAction }));
    fireEvent.change(screen.getByLabelText(t.emailNew), { target: { value: "new@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: t.emailSendOwnCode }));
    await screen.findByText(/нет образца/);
    expect(markup(container)).toMatchSnapshot("отказ");

    fireEvent.click(screen.getByRole("button", { name: t.cancel }));
    expect(markup(container)).toMatchSnapshot("закрыта");
  });
});
