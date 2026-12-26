import { beforeEach, describe, expect, it } from "vitest";

import { isSameTabClick, rememberLocaleSwitch, takeLocaleSwitch } from "./locale-switch";

const NOW = 1_760_000_000_000;

const click = { button: 0, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false };

describe("смена языка как событие", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  it("переход, дошедший до страницы на целевом языке, подтверждается один раз", () => {
    rememberLocaleSwitch("ru", "en", NOW);

    expect(takeLocaleSwitch("en", NOW + 1200)).toEqual({ from: "ru", to: "en" });
    // Перезагрузка, «назад», второй монтаж эффекта — отметки больше нет.
    expect(takeLocaleSwitch("en", NOW + 1300)).toBeNull();
  });

  it("страница на прежнем языке — переход не состоялся, и отметка стирается", () => {
    rememberLocaleSwitch("ru", "en", NOW);

    expect(takeLocaleSwitch("ru", NOW + 500)).toBeNull();
    expect(takeLocaleSwitch("en", NOW + 600)).toBeNull();
  });

  it("устаревшая отметка не срабатывает на случайной загрузке", () => {
    rememberLocaleSwitch("en", "ru", NOW);

    expect(takeLocaleSwitch("ru", NOW + 30_001)).toBeNull();
  });

  it("испорченная или чужая запись не даёт события", () => {
    sessionStorage.setItem("shk-locale-switch", "{");
    expect(takeLocaleSwitch("en", NOW)).toBeNull();

    sessionStorage.setItem("shk-locale-switch", JSON.stringify({ from: "de", to: "en", at: NOW }));
    expect(takeLocaleSwitch("en", NOW)).toBeNull();

    sessionStorage.setItem("shk-locale-switch", JSON.stringify({ from: "en", to: "en", at: NOW }));
    expect(takeLocaleSwitch("en", NOW)).toBeNull();
  });

  it("в этой же вкладке открывает только левый клик без модификаторов", () => {
    expect(isSameTabClick(click)).toBe(true);
    expect(isSameTabClick({ ...click, ctrlKey: true })).toBe(false);
    expect(isSameTabClick({ ...click, metaKey: true })).toBe(false);
    expect(isSameTabClick({ ...click, shiftKey: true })).toBe(false);
    expect(isSameTabClick({ ...click, button: 1 })).toBe(false);
    expect(isSameTabClick({ ...click, defaultPrevented: true })).toBe(false);
  });
});
