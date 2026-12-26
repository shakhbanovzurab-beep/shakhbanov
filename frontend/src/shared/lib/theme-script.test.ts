import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import { THEME_SCRIPT, THEME_SCRIPT_HASH } from "./theme-script";

/**
 * Отпечаток и скрипт обязаны совпадать.
 *
 * Их двое, и разъезжаются они молча: правка скрипта не ломает ни сборку, ни
 * типы — просто браузер перестаёт его выполнять, тема мигает при каждом
 * переходе, а в консоли остаётся одна строка про политику содержимого, которую
 * никто не читает. Тест переводит это в падение сборки.
 */
describe("отпечаток скрипта темы", () => {
  it("посчитан по текущему содержимому", () => {
    const digest = createHash("sha256").update(THEME_SCRIPT, "utf8").digest("base64");

    expect(THEME_SCRIPT_HASH).toBe(`sha256-${digest}`);
  });

  it("записан в форме, которую понимает script-src", () => {
    expect(THEME_SCRIPT_HASH).toMatch(/^sha256-[A-Za-z0-9+/]+=*$/);
  });
});
