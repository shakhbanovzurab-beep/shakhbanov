import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { usePushDevice } from "@/features/notifications/lib/usePushDevice";
import type { PushState } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";

import { stubApi } from "./account.samples";
import { PushSetting } from "./PushSetting";

/**
 * Переключатель push в «Настройках» так, как его видит читатель.
 *
 * Push API подменяется целиком: jsdom его не знает, а проверить надо ровно
 * обещания интерфейса — разрешение спрашивается только по нажатию, запрет и
 * отсутствие поддержки объясняются, подписка сверяется с сервером.
 */

const t = getDictionary("ru");
const ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc";
const KEY = "BBB-rG63SpNG2Rq0RXgOIw8VcUJZMFFxLpo9MdxhZZmYcVkdQFCerOHb51u9ZfwjmqvaR0jTxZ7ktME0sVmI-cM";

function state(change: Partial<PushState> = {}): PushState {
  return { enabled: true, public_key: KEY, devices: [], this_device: false, ...change };
}

/** Браузер с Push API: разрешение, воркер и подписка в памяти. */
function browser(options: { permission?: string; grant?: string; subscribed?: boolean }) {
  const unsubscribe = vi.fn(async () => {
    current = null;
    return true;
  });
  const subscription = {
    endpoint: ENDPOINT,
    options: { applicationServerKey: null },
    unsubscribe,
    toJSON: () => ({ endpoint: ENDPOINT, keys: { p256dh: "p", auth: "a" } }),
  };
  let current: typeof subscription | null = options.subscribed ? subscription : null;
  const registration = {
    pushManager: {
      getSubscription: async () => current,
      subscribe: async () => {
        current = subscription;
        return subscription;
      },
    },
  };
  const requestPermission = vi.fn(async () => options.grant ?? "granted");
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: {
      getRegistration: async () => registration,
      register: async () => registration,
      ready: Promise.resolve(registration),
    },
  });
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
  vi.stubGlobal("PushManager", class {});
  vi.stubGlobal("Notification", { permission: options.permission ?? "default", requestPermission });
  return { requestPermission, unsubscribe };
}

function Harness() {
  return <PushSetting push={usePushDevice()} locale="ru" />;
}

const toggle = () => screen.getByRole("switch", { name: new RegExp(t.pushTitle) });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
  Reflect.deleteProperty(window, "isSecureContext");
});

describe("переключатель push", () => {
  it("объясняет, что браузер не умеет push, и ничего не спрашивает", () => {
    const calls = stubApi({});
    render(<Harness />);

    expect(toggle().textContent).toContain(t.pushUnsupported);
    expect((toggle() as HTMLButtonElement).disabled).toBe(true);
    expect(calls).toEqual([]);
  });

  it("на iPhone без экрана «Домой» советует установить", () => {
    stubApi({});
    vi.stubGlobal("navigator", {
      userAgent: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1",
      maxTouchPoints: 5,
    });
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    render(<Harness />);

    expect(toggle().textContent).toContain(t.pushInstall);
  });

  it("спрашивает разрешение только по нажатию и подписывает браузер", async () => {
    const fake = browser({});
    const calls = stubApi({
      "POST /notifications/push/state": state(),
      "POST /notifications/push/subscriptions": state({ this_device: true }),
    });
    render(<Harness />);
    await waitFor(() => expect((toggle() as HTMLButtonElement).disabled).toBe(false));
    expect(fake.requestPermission).not.toHaveBeenCalled();

    fireEvent.click(toggle());

    await waitFor(() => expect(toggle().getAttribute("aria-checked")).toBe("true"));
    expect(fake.requestPermission).toHaveBeenCalledOnce();
    expect(toggle().textContent).toContain(t.pushStateOn);
    expect(screen.getByRole("button", { name: t.pushTest })).toBeTruthy();
    const saved = calls.find((call) => call.path === "/notifications/push/subscriptions");
    expect(saved?.body).toEqual({ endpoint: ENDPOINT, keys: { p256dh: "p", auth: "a" } });
  });

  it("закрытое окно разрешения — не отказ: переключатель остаётся доступным", async () => {
    browser({ grant: "default" });
    stubApi({ "POST /notifications/push/state": state() });
    render(<Harness />);
    await waitFor(() => expect((toggle() as HTMLButtonElement).disabled).toBe(false));

    fireEvent.click(toggle());

    await screen.findByText(t.pushDismissed);
    expect(toggle().getAttribute("aria-checked")).toBe("false");
    expect((toggle() as HTMLButtonElement).disabled).toBe(false);
  });

  it("запрет в браузере объясняет, где его снять", async () => {
    browser({ permission: "denied" });
    stubApi({ "POST /notifications/push/state": state() });
    render(<Harness />);

    await waitFor(() => expect(toggle().textContent).toContain(t.pushDenied));
    expect((toggle() as HTMLButtonElement).disabled).toBe(true);
  });

  it("сервер без ключей — push недоступен, и это сказано", async () => {
    browser({});
    stubApi({ "POST /notifications/push/state": state({ enabled: false, public_key: null }) });
    render(<Harness />);

    await waitFor(() => expect(toggle().textContent).toContain(t.pushUnavailable));
  });

  it("выключает push на этом устройстве у браузера и на сервере", async () => {
    const fake = browser({ permission: "granted", subscribed: true });
    const calls = stubApi({
      "POST /notifications/push/state": state({ this_device: true }),
      "POST /notifications/push/unsubscribe": state(),
    });
    render(<Harness />);
    await waitFor(() => expect(toggle().getAttribute("aria-checked")).toBe("true"));

    fireEvent.click(toggle());

    await waitFor(() => expect(toggle().getAttribute("aria-checked")).toBe("false"));
    expect(fake.unsubscribe).toHaveBeenCalledOnce();
    const gone = calls.find((call) => call.path === "/notifications/push/unsubscribe");
    expect(gone?.body).toEqual({ endpoint: ENDPOINT });
  });

  it("подписку, забытую сервером, снимает и в браузере", async () => {
    const fake = browser({ permission: "granted", subscribed: true });
    stubApi({ "POST /notifications/push/state": state({ this_device: false }) });
    render(<Harness />);

    await waitFor(() => expect(fake.unsubscribe).toHaveBeenCalledOnce());
    expect(toggle().getAttribute("aria-checked")).toBe("false");
  });
});
