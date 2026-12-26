import { beforeEach, describe, expect, it } from "vitest";

import { openTab } from "./tabs-navigation";
import { TABS, isTab } from "./tabs";

/**
 * Разделы кабинета живут в адресе, а не в состоянии компонента.
 *
 * Иначе после «назад» адрес и содержимое расходятся, а ссылка на раздел
 * перестаёт что-либо значить: круг читателя в шапке ведёт в уведомления
 * именно адресом.
 */

beforeEach(() => {
  window.history.replaceState(null, "", "/account");
});

describe("разделы кабинета", () => {
  it("порядок зафиксирован прототипом", () => {
    expect([...TABS]).toEqual([
      "profile",
      "notifications",
      "comments",
      "notes",
      "saved",
      "purchases",
      "settings",
      "security",
    ]);
  });

  it("узнаёт свои разделы и отвергает чужое", () => {
    expect(isTab("notes")).toBe(true);
    expect(isTab("admin")).toBe(false);
    expect(isTab(undefined)).toBe(false);
    expect(isTab(null)).toBe(false);
  });

  it("открытие раздела правит адрес, а не перезагружает страницу", () => {
    openTab("security");

    expect(new URL(window.location.href).searchParams.get("tab")).toBe(
      "security",
    );
  });

  it("прежние параметры адреса переживают переключение", () => {
    window.history.replaceState(null, "", "/account?utm_source=letter");

    openTab("notes");

    const params = new URL(window.location.href).searchParams;
    expect(params.get("tab")).toBe("notes");
    expect(params.get("utm_source")).toBe("letter");
  });
});
