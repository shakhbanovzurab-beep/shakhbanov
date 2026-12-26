import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPosition, readPosition, reportSegment, writePosition } from "./position";

/**
 * Место, на котором читатель остановился.
 *
 * Проверяется не столько запись и чтение, сколько поведение при недоступном
 * хранилище: в приватном окне обращение к нему бросает исключение, а не
 * возвращает пусто, и необёрнутое чтение роняло бы проигрыватель целиком.
 */

const POST = "9f1c";

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("хранение места", () => {
  it("возвращает записанное", () => {
    writePosition(POST, 42, 123_456.7);
    expect(readPosition(POST)).toMatchObject({ segment: 42, ms: 123_457 });
  });

  it("не знает о материале, который не слушали", () => {
    expect(readPosition(POST)).toBeNull();
  });

  it("забывает дослушанное", () => {
    writePosition(POST, 42, 1000);
    clearPosition(POST);
    expect(readPosition(POST)).toBeNull();
  });

  it("не предлагает вернуться в позапрошлый год", () => {
    const old = { segment: 3, ms: 1000, at: Date.now() - 1000 * 60 * 60 * 24 * 400 };
    window.localStorage.setItem("aud1:9f1c", JSON.stringify(old));
    expect(readPosition(POST)).toBeNull();
  });

  it("переживает испорченную запись", () => {
    window.localStorage.setItem("aud1:9f1c", "{не json");
    expect(readPosition(POST)).toBeNull();
  });

  it("переживает запрет на хранение", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("хранилище выключено");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("хранилище выключено");
    });
    expect(() => writePosition(POST, 1, 1)).not.toThrow();
    expect(readPosition(POST)).toBeNull();
  });
});

describe("отчёт серверу", () => {
  it("шлёт долю по номеру фразы и не трогает глубину прокрутки", async () => {
    const beacon = vi.fn<(url: string, body?: BodyInit | null) => boolean>(() => true);
    vi.stubGlobal("navigator", { ...navigator, sendBeacon: beacon });

    reportSegment(POST, 24, 100);

    expect(beacon).toHaveBeenCalledOnce();
    const [url, blob] = beacon.mock.calls[0];
    expect(url).toBe(`/api/v1/posts/${POST}/progress`);
    await (blob as Blob).text().then((raw: string) => {
      // Слушатель ничего не прокручивал: записывать ему прокрутку значило бы
      // искажать статистику дочитываний.
      expect(JSON.parse(raw)).toEqual({
        percent: 0.25,
        scroll_depth: 0,
        seconds_spent: 0,
        segment: 24,
      });
    });
  });

  it("молчит, когда кусков нет", () => {
    const beacon = vi.fn<(url: string, body?: BodyInit | null) => boolean>(() => true);
    vi.stubGlobal("navigator", { ...navigator, sendBeacon: beacon });
    reportSegment(POST, 0, 0);
    expect(beacon).not.toHaveBeenCalled();
  });
});
