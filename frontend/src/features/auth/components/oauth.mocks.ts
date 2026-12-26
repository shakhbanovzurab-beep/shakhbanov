import { vi } from "vitest";

/**
 * Подделки SDK Яндекс ID и VK ID для тестов окна входа.
 *
 * Настоящие SDK рисуют кнопки в чужих фреймах, которых в тестовом DOM нет.
 * Подделка отдаёт ровно то, что форма берёт у SDK: Яндекс — обещание с
 * обработчиком нажатия, VK — подписку на событие входа. Подключаются в
 * тесте через `vi.mock(…, () => import("./oauth.mocks").then(…))`, и тест
 * видит то же состояние, что и форма.
 */

/** Кнопка Яндекса: `init` настраивает тест. */
export const yandexSdk = { init: vi.fn() };

/** Подписки, которые форма повесила на кнопку VK ID One Tap. */
export const vkHandlers = new Map<string, (payload: unknown) => void>();

export const yandexSuggestModule = {
  loadYandexSuggest: () => Promise.resolve(yandexSdk),
  yandexQuery: (clientId: string) => ({ client_id: clientId }),
  pageTheme: () => "light",
  WIDGET_TIMEOUT_MS: 60_000,
  hasWidget: () => true,
};

class OneTap {
  render() {
    return this;
  }
  on(event: string, handler: (payload: unknown) => void) {
    vkHandlers.set(event, handler);
    return this;
  }
  off(event: string) {
    vkHandlers.delete(event);
    return this;
  }
  close() {}
}

export const vkidModule = {
  Config: { init: vi.fn() },
  OneTap,
  ConfigResponseMode: { Callback: "callback" },
  ConfigSource: { LOWCODE: "lowcode" },
  Scheme: { LIGHT: "light", DARK: "dark" },
  Languages: { RUS: 0, ENG: 3 },
  WidgetEvents: { ERROR: "error" },
  OneTapInternalEvents: { LOGIN_SUCCESS: "login" },
};
