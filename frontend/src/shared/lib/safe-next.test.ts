import { describe, expect, it } from "vitest";

import { DEFAULT_NEXT, safeNext } from "./safe-next";

/**
 * Адрес возврата после входа — классическая точка открытого редиректа.
 *
 * Тест держит именно те формы, которые прошли бы прежнюю проверку
 * `startsWith("/")`: браузер разбирает их как чужой origin, а строка при этом
 * начинается со слэша.
 */
describe("safeNext", () => {
  it("пропускает внутренний путь целиком", () => {
    expect(safeNext("/account")).toBe("/account");
    expect(safeNext("/blog/x?a=1#h")).toBe("/blog/x?a=1#h");
  });

  it.each([
    ["//evil.example", "протокол-относительный адрес"],
    ["//evil.example/path", "он же с путём"],
    ["/\\evil.example", "обратный слэш браузеры приводят к прямому"],
    ["/\\\\evil.example", "два обратных слэша"],
    ["https://evil.example", "абсолютный адрес"],
    ["http://evil.example", "он же без TLS"],
    ["javascript:alert(1)", "схема со скриптом"],
    ["", "пустая строка"],
  ])("отвергает %s — %s", (raw) => {
    expect(safeNext(raw)).toBe(DEFAULT_NEXT);
  });

  it("отвергает отсутствующее значение", () => {
    expect(safeNext(undefined)).toBe(DEFAULT_NEXT);
    expect(safeNext(null)).toBe(DEFAULT_NEXT);
  });

  it("не даёт увести на чужой origin через обход разбора", () => {
    // Все три формы браузер разрешает не в свой origin; ни одна не должна
    // вернуться наружу как «внутренний путь».
    for (const raw of ["/\t/evil.example", "/\n/evil.example", "/ /evil.example"]) {
      const result = safeNext(raw);
      const resolved = new URL(result, "https://own.example");
      expect(resolved.origin).toBe("https://own.example");
    }
  });
});
