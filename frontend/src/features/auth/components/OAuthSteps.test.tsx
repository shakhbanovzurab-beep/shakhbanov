import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getDictionary } from "@/shared/i18n/dictionary";

import { failure, stubAuthApi, stubScreen } from "./auth.samples";
import { AuthFlow, type AuthFlowProps } from "./AuthFlow";

/**
 * Шаги после возврата от сервиса: галочки согласий нового читателя и код из
 * письма для почты, которую провайдер не подтверждал. Форма открывается
 * сразу на шаге — по адресу, на который привёл сервер, — и фирменные кнопки
 * в ней не участвуют.
 */

const navigate = vi.hoisted(() => vi.fn());
vi.mock("@/features/auth/lib/navigate", () => ({ hardNavigate: navigate }));

const t = getDictionary("ru");
const PROVIDERS = [
  { key: "yandex", title: "Яндекс", client_id: "ya-client" },
  { key: "vk", title: "VK ID", client_id: "54321" },
];

function show(extra: Partial<AuthFlowProps> = {}) {
  return render(
    <AuthFlow
      next="/blog/x"
      locale="ru"
      captchaSiteKey=""
      start={{ kind: "email" }}
      providers={PROVIDERS}
      oauthError={null}
      {...extra}
    />,
  );
}

beforeEach(() => {
  stubScreen();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  navigate.mockClear();
});

describe("шаги после сервиса", () => {
  it("возврат переходом сразу открывает галочки согласий", () => {
    stubAuthApi({});
    show({ start: { kind: "consent", provider: "vk" } });
    expect(
      screen.getByRole("heading", { name: t.oauthConsentTitle }),
    ).toBeTruthy();
    expect(screen.getByText("VK ID")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: t.oauthLinkRestart }));
    expect(screen.getByLabelText(t.emailLabel)).toBeTruthy();
  });

  it("код из письма подключает сервис с неподтверждённой почтой", async () => {
    const calls = stubAuthApi({
      "POST /auth/oauth/link/confirm": {
        status: 200,
        body: { registered: true },
      },
    });
    show({ start: { kind: "link", provider: "vk" } });

    expect(
      screen.getByRole("heading", { name: t.oauthLinkTitle }),
    ).toBeTruthy();
    fireEvent.change(screen.getByLabelText(t.codeLabel), {
      target: { value: "12 34 56" },
    });

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
    expect(calls[0]).toEqual({
      method: "POST",
      path: "/auth/oauth/link/confirm",
      body: { code: "123456" },
    });
  });

  it("неверный код — строка под полем, а «другой способ» ведёт к почте", async () => {
    stubAuthApi({
      "POST /auth/oauth/link/confirm": failure(
        401,
        "code_invalid",
        "Код неверен или устарел",
      ),
    });
    show({ start: { kind: "link", provider: "yandex" } });

    fireEvent.change(screen.getByLabelText(t.codeLabel), {
      target: { value: "000000" },
    });
    expect((await screen.findByRole("alert")).textContent).toBe(
      "Код неверен или устарел",
    );
    expect(navigate).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: t.oauthLinkRestart }));
    expect(screen.getByLabelText(t.emailLabel)).toBeTruthy();
  });
});
