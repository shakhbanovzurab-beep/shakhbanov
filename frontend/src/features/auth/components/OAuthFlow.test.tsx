import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { takeWelcome } from "@/features/auth/lib/welcome";
import { getDictionary } from "@/shared/i18n/dictionary";

import { failure, stubAuthApi, stubScreen } from "./auth.samples";
import { AuthFlow, type AuthFlowProps } from "./AuthFlow";
import { vkHandlers, yandexSdk } from "./oauth.mocks";

/**
 * Вход через Яндекс ID и VK ID глазами читателя: фирменные кнопки под формой
 * почты, согласия нового читателя, второй фактор и запасная кнопка.
 *
 * SDK провайдеров подменяются: их кнопки рисуют чужие фреймы, которых в
 * тестовом DOM нет. Проверяется то, что делает с их ответом наша форма.
 */

const navigate = vi.hoisted(() => vi.fn());
vi.mock("@/features/auth/lib/navigate", () => ({ hardNavigate: navigate }));

vi.mock("@/features/auth/lib/yandex-suggest", () =>
  import("./oauth.mocks").then((mocks) => mocks.yandexSuggestModule),
);
vi.mock("@vkid/sdk", () =>
  import("./oauth.mocks").then((mocks) => mocks.vkidModule),
);

const yandex = yandexSdk;
const vk = { handlers: vkHandlers };

const t = getDictionary("ru");
const YANDEX = { key: "yandex", title: "Яндекс", client_id: "ya-client" };
const VK = { key: "vk", title: "VK ID", client_id: "54321" };
const START = {
  url: "https://id.vk.ru/authorize",
  state: "s".repeat(43),
  code_challenge: "c",
  redirect_uri: "r",
};
const VK_START = { "POST /auth/oauth/vk/start": { status: 200, body: START } };

function show(extra: Partial<AuthFlowProps> = {}) {
  return render(
    <AuthFlow
      next="/blog/x"
      locale="ru"
      captchaSiteKey=""
      start={{ kind: "email" }}
      providers={[YANDEX, VK]}
      oauthError={null}
      {...extra}
    />,
  );
}

beforeEach(() => {
  stubScreen();
  yandex.init.mockReset();
  // Кнопка Яндекса не нажата: обещание SDK не исполняется.
  yandex.init.mockReturnValue(new Promise(() => {}));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  navigate.mockClear();
  vk.handlers.clear();
  window.localStorage.clear();
});

/** Кнопка Яндекса «нажата»: SDK отдаёт обработчик, тот — токен. */
function yandexSignsIn() {
  yandex.init.mockResolvedValue({
    handler: () => Promise.resolve({ access_token: "ya-token" }),
  });
}

describe("фирменные кнопки", () => {
  it("стоят под кнопкой «Продолжить с почтой», за разделителем «или»", () => {
    stubAuthApi(VK_START);
    const { container } = show();
    const nodes = [
      ...container.querySelectorAll("button[type=submit], p, div[id^=ya-id]"),
    ];
    const submit = nodes.findIndex(
      (node) => node.textContent === t.authContinue,
    );
    const divider = nodes.findIndex((node) => node.textContent === t.authOr);
    const widget = nodes.findIndex((node) => node.id.startsWith("ya-id"));
    expect(submit).toBeGreaterThanOrEqual(0);
    expect(divider).toBeGreaterThan(submit);
    expect(widget).toBeGreaterThan(divider);
  });

  it("Яндекс: новый читатель ставит галочки и только потом получает аккаунт", async () => {
    yandexSignsIn();
    const calls = stubAuthApi({
      ...VK_START,
      "POST /auth/oauth/yandex/token": {
        status: 200,
        body: { status: "consent", provider: "yandex", registered: false },
      },
      "POST /auth/oauth/signup": {
        status: 200,
        body: { status: "signed_in", provider: "yandex", registered: true },
      },
    });
    show();

    const submit = await screen.findByRole("button", {
      name: t.oauthConsentSubmit,
    });
    expect(screen.getByText("Яндекс")).toBeTruthy();
    expect(submit).toHaveProperty("disabled", true);

    fireEvent.click(screen.getAllByRole("checkbox")[0]);
    fireEvent.click(submit);

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
    expect(calls).toContainEqual({
      method: "POST",
      path: "/auth/oauth/yandex/token",
      body: { access_token: "ya-token" },
    });
    expect(calls).toContainEqual({
      method: "POST",
      path: "/auth/oauth/signup",
      body: { accepted_terms: true, marketing_consent: false },
    });
    expect(takeWelcome()).toBe(true);
  });

  it("VK ID: код уходит серверу с меткой похода, вход — без кода из письма", async () => {
    const calls = stubAuthApi({
      ...VK_START,
      "POST /auth/oauth/vk/code": {
        status: 200,
        body: { status: "signed_in", provider: "vk", registered: false },
      },
    });
    show();

    await waitFor(() => expect(vk.handlers.has("login")).toBe(true));
    vk.handlers.get("login")?.({ code: "vk-code", device_id: "dev" });

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/blog/x"));
    expect(calls).toContainEqual({
      method: "POST",
      path: "/auth/oauth/vk/code",
      body: { code: "vk-code", device_id: "dev", state: START.state },
    });
  });

  it("второй фактор после фирменной кнопки открывает шаг кода", async () => {
    yandexSignsIn();
    stubAuthApi({
      ...VK_START,
      "POST /auth/oauth/yandex/token": failure(
        401,
        "mfa_required",
        "Введите код",
      ),
    });
    show();

    expect(await screen.findByLabelText(t.mfaCode)).toBeTruthy();
  });

  it("SDK не загрузился — на его месте обычная кнопка с переходом", async () => {
    yandex.init.mockRejectedValue({ code: "not_available" });
    stubAuthApi(VK_START);
    show();

    expect(
      await screen.findByRole("button", { name: "Войти через Яндекс" }),
    ).toBeTruthy();
  });

  it("на телефоне — квадратные знаки в одну строку: слева Яндекс, справа VK", async () => {
    stubScreen(true);
    yandex.init.mockReturnValue(new Promise(() => {}));
    stubAuthApi(VK_START);
    const { container } = show();

    expect(screen.getByText(t.oauthIconsLead)).toBeTruthy();
    await waitFor(() => expect(yandex.init).toHaveBeenCalled());
    expect(yandex.init.mock.calls[0]?.[2]).toMatchObject({
      view: "button",
      buttonView: "icon",
      buttonSize: "xl",
    });
    const row = container.querySelector("div[id^=ya-id]")?.parentElement;
    expect(row?.className).toContain("flex justify-center");
    const slots = [...(row?.children ?? [])];
    expect(slots).toHaveLength(2);
    expect(slots[0]?.id.startsWith("ya-id")).toBe(true);
    expect(slots.every((slot) => slot.className.includes("size-11"))).toBe(
      true,
    );
  });

  it("отказ сервиса объясняется словами, а не кодом из адреса", () => {
    stubAuthApi(VK_START);
    show({ oauthError: "oauth_cancelled" });
    expect(screen.getByRole("alert").textContent).toBe(t.oauthCancelled);
    cleanup();

    show({ oauthError: "<img src=x onerror=alert(1)>" });
    expect(screen.getByRole("alert").textContent).toBe(t.oauthFailed);
  });
});
