import { beforeEach, describe, expect, it, vi } from "vitest";

import { applyTheme, readPreference, readTheme, resolveTheme, subscribeTheme } from "./theme";
import { THEME_KEY } from "./theme-script";

/**
 * Тема имеет три состояния, и третье до этой правки не работало.
 *
 * «Как в системе» жило булевым флагом в настройках аккаунта, который не читал
 * никто: скрипт знал только светлую и тёмную и по умолчанию ставил светлую.
 * Читатель, не трогавший переключатель, получал светлую тему в любое время
 * суток, а тумблер в кабинете обещал обратное.
 */

function systemPrefersDark(dark: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({
      matches: dark,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  document.documentElement.removeAttribute("data-theme-pref");
  systemPrefersDark(false);
});

describe("тема", () => {
  it("«как в системе» следует за системой, а не за умолчанием", () => {
    systemPrefersDark(true);

    expect(resolveTheme("system")).toBe("dark");

    systemPrefersDark(false);

    expect(resolveTheme("system")).toBe("light");
  });

  it("явный выбор системе не подчиняется", () => {
    systemPrefersDark(true);

    expect(resolveTheme("light")).toBe("light");
  });

  it("применение ставит оба атрибута и запоминает выбор", () => {
    systemPrefersDark(true);

    applyTheme("system");

    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme-pref")).toBe("system");
    expect(localStorage.getItem(THEME_KEY)).toBe("system");
    expect(readTheme()).toBe("dark");
    expect(readPreference()).toBe("system");
  });

  it("«светлая при тёмной системе» — это выбор, а не совпадение", () => {
    systemPrefersDark(true);

    applyTheme("light");

    // Показывается светлая, но предпочтение — именно «светлая», а не
    // «как в системе»: по этой разнице кабинет отмечает активный пункт.
    expect(readTheme()).toBe("light");
    expect(readPreference()).toBe("light");
  });

  it("запрет записи в хранилище не ломает переключение", () => {
    systemPrefersDark(false);
    const setItem = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("private mode");
    });

    expect(() => applyTheme("dark")).not.toThrow();
    expect(readTheme()).toBe("dark");

    setItem.mockRestore();
  });
});

/**
 * Сорванная гидратация (Safari на iPhone оборачивает номера в ссылки) заставляет
 * React перерисовать корень и снять с <html> все атрибуты. Страница остаётся
 * тёмной по системе, а тумблер вставал на светлую.
 */
describe("тема после того, как React снял атрибуты с <html>", () => {
  function stripRoot() {
    document.documentElement.removeAttribute("data-theme");
    document.documentElement.removeAttribute("data-theme-pref");
  }

  it("без атрибутов показывает то же, что CSS: тему системы", () => {
    systemPrefersDark(true);

    expect(readTheme()).toBe("dark");
  });

  it("без атрибутов помнит явный выбор читателя", () => {
    systemPrefersDark(true);
    applyTheme("light");
    stripRoot();

    expect(readPreference()).toBe("light");
    expect(readTheme()).toBe("light");
  });

  it("подписка возвращает атрибуты из сохранённого выбора", () => {
    systemPrefersDark(true);
    applyTheme("light");
    stripRoot();

    const unsubscribe = subscribeTheme(() => {});

    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(document.documentElement.getAttribute("data-theme-pref")).toBe("light");
    unsubscribe();
  });

  it("снятые при открытой подписке атрибуты возвращаются", async () => {
    systemPrefersDark(true);
    applyTheme("dark");
    const onChange = vi.fn();
    const unsubscribe = subscribeTheme(onChange);

    stripRoot();
    await Promise.resolve();

    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(onChange).toHaveBeenCalled();
    unsubscribe();
  });
});
