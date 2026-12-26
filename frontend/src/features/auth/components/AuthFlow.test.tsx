import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { takeWelcome } from "@/features/auth/lib/welcome";
import type { Locale } from "@/shared/api/types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { failure, stubAuthApi, stubScreen } from "./auth.samples";
import { AuthFlow, type AuthFlowProps } from "./AuthFlow";

/**
 * Вход по почте как его видит читатель: адрес, согласие, код, второй шаг.
 *
 * Ответы сервера подменяются на уровне `fetch`; уход со страницы — модулем
 * `navigate`, потому что `window.location` тестовому DOM не подменить.
 */

const navigate = vi.hoisted(() => vi.fn());
vi.mock("@/features/auth/lib/navigate", () => ({ hardNavigate: navigate }));

const t = getDictionary("ru");
const EMAIL = "anna@example.com";

function show(locale: Locale = "ru", extra: Partial<AuthFlowProps> = {}) {
  return render(
    <AuthFlow
      next="/blog/x"
      locale={locale}
      captchaSiteKey=""
      start={{ kind: "email" }}
      providers={[]}
      oauthError={null}
      {...extra}
    />,
  );
}

/** Адрес, согласие, «Продолжить с почтой» — и ждём шаг кода. */
async function sendEmail() {
  fireEvent.change(screen.getByLabelText(t.emailLabel), { target: { value: ` ${EMAIL} ` } });
  fireEvent.click(screen.getAllByRole("checkbox")[0]);
  fireEvent.click(screen.getByRole("button", { name: t.authContinue }));
  await screen.findByLabelText(t.codeLabel);
}

beforeEach(() => {
  stubScreen();
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  navigate.mockClear();
});

describe("вход по почте", () => {
  it("один экран для входа и регистрации, без пароля, на обоих языках", () => {
    stubAuthApi({});
    const ru = show();
    expect(ru.container.innerHTML).toMatchSnapshot("ru");
    expect(ru.container.querySelector("input[type=password]")).toBeNull();
    expect(screen.getByLabelText(t.emailLabel).getAttribute("autocomplete")).toBe("email");
    ru.unmount();

    const en = show("en");
    expect(en.container.innerHTML).toMatchSnapshot("en");
    // Английская версия не показывает ни одной русской буквы.
    expect(en.container.textContent).not.toMatch(/[а-яё]/i);
  });

  it("не отправляет адрес без согласия на обработку данных", async () => {
    const calls = stubAuthApi({ "POST /auth/email": { status: 202, body: { status: "sent" } } });
    show();
    const submit = screen.getByRole("button", { name: t.authContinue });
    fireEvent.change(screen.getByLabelText(t.emailLabel), { target: { value: EMAIL } });
    expect(submit).toHaveProperty("disabled", true);

    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    expect(submit).toHaveProperty("disabled", false);
    fireEvent.click(screen.getAllByRole("checkbox")[1]);
    fireEvent.click(submit);
    await screen.findByLabelText(t.codeLabel);
    expect(calls).toEqual([
      {
        method: "POST",
        path: "/auth/email",
        body: { email: EMAIL, accepted_terms: true, marketing_consent: true, captcha_token: "" },
      },
    ]);
  });

  it("показывает отказ сервера строкой под формой", async () => {
    stubAuthApi({ "POST /auth/email": failure(429, "rate_limited", "Слишком часто") });
    show();
    fireEvent.change(screen.getByLabelText(t.emailLabel), { target: { value: EMAIL } });
    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    fireEvent.click(screen.getByRole("button", { name: t.authContinue }));
    expect((await screen.findByRole("alert")).textContent).toBe("Слишком часто");
    expect(screen.getByLabelText(t.emailLabel).getAttribute("aria-invalid")).toBe("true");
  });

  it("код новичка входит, ставит метку приветствия и уводит по адресу возврата", async () => {
    const calls = stubAuthApi({
      "POST /auth/email": { status: 202, body: { status: "sent" } },
      "POST /auth/code": { status: 200, body: { registered: true } },
    });
    const { container } = show();
    await sendEmail();
    expect(container.innerHTML).toMatchSnapshot("шаг кода");
    const field = screen.getByLabelText(t.codeLabel);
    expect(field.getAttribute("inputmode")).toBe("numeric");
    expect(field.getAttribute("autocomplete")).toBe("one-time-code");

    // Шесть цифр — и форма уходит сама, без нажатия кнопки.
    fireEvent.change(field, { target: { value: "12 34 56" } });
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
    expect(calls.at(-1)).toEqual({ method: "POST", path: "/auth/code", body: { email: EMAIL, code: "123456" } });
    expect(takeWelcome()).toBe(true);
  });

  it("вернувшегося читателя не встречает конфетти", async () => {
    stubAuthApi({
      "POST /auth/email": { status: 202, body: { status: "sent" } },
      "POST /auth/code": { status: 200, body: { registered: false } },
    });
    show();
    await sendEmail();
    fireEvent.change(screen.getByLabelText(t.codeLabel), { target: { value: "123456" } });
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
    expect(takeWelcome()).toBe(false);
  });

  it("неверный код — строка ошибки у поля, второй фактор — следующий шаг", async () => {
    const replies = {
      "POST /auth/email": { status: 202, body: { status: "sent" } },
      "POST /auth/code": failure(401, "code_invalid", "Код неверен или устарел"),
    };
    stubAuthApi(replies);
    show();
    await sendEmail();
    fireEvent.change(screen.getByLabelText(t.codeLabel), { target: { value: "000000" } });
    expect((await screen.findByRole("alert")).textContent).toBe("Код неверен или устарел");
    expect(navigate).not.toHaveBeenCalled();

    replies["POST /auth/code"] = failure(401, "mfa_required", "");
    fireEvent.change(screen.getByLabelText(t.codeLabel), { target: { value: "11111" } });
    fireEvent.change(screen.getByLabelText(t.codeLabel), { target: { value: "111111" } });
    expect(await screen.findByRole("heading", { name: t.mfaStepTitle })).toBeTruthy();
  });

  it("«Другой адрес» возвращает к почте с введённым адресом и согласием", async () => {
    stubAuthApi({ "POST /auth/email": { status: 202, body: { status: "sent" } } });
    show();
    await sendEmail();
    fireEvent.click(screen.getByRole("button", { name: t.codeOtherEmail }));
    expect(screen.getByLabelText(t.emailLabel)).toHaveProperty("value", EMAIL);
    expect(screen.getAllByRole("checkbox")[0]).toHaveProperty("checked", true);
    expect(document.activeElement).toBe(screen.getByLabelText(t.emailLabel));
  });

  it("ссылка из письма со вторым фактором открывает сразу его", async () => {
    stubAuthApi({ "POST /auth/2fa": { status: 200 } });
    show("ru", { start: { kind: "mfa" } });
    fireEvent.change(screen.getByLabelText(t.mfaCode), { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: t.mfaStepSubmit }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
  });
});
