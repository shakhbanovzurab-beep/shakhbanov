import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchCues, segmentAt, timeOfSegment, type Cues } from "./cues";

/**
 * Лента меток — единственное, что связывает секунду записи с фразой в тексте.
 *
 * Ошибка здесь не падает и не видна в логах: подсветка просто стоит не на той
 * строке, и заметить это может только человек, слушающий статью с открытым
 * текстом. Поэтому проверяются границы, а не «работает ли вообще».
 */

const CUES: Cues = { version: 1, duration_ms: 10_000, starts: [0, 1000, 4000, 9000] };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("segmentAt", () => {
  it("отдаёт первую фразу до её начала", () => {
    expect(segmentAt(CUES, -50)).toBe(0);
    expect(segmentAt(CUES, 0)).toBe(0);
  });

  it("переключает фразу ровно на её метке, а не после", () => {
    expect(segmentAt(CUES, 999)).toBe(0);
    expect(segmentAt(CUES, 1000)).toBe(1);
    expect(segmentAt(CUES, 3999)).toBe(1);
    expect(segmentAt(CUES, 4000)).toBe(2);
  });

  it("держит последнюю фразу до конца записи", () => {
    expect(segmentAt(CUES, 9000)).toBe(3);
    expect(segmentAt(CUES, 999_999)).toBe(3);
  });

  it("не падает на пустой ленте", () => {
    expect(segmentAt({ version: 1, duration_ms: 0, starts: [] }, 5)).toBe(0);
  });

  it("совпадает с прямым перебором на длинной ленте", () => {
    // Двоичный поиск выбран ради частоты вызовов, а не ради ответа: ответ
    // обязан совпадать с очевидным перебором на каждой метке.
    const starts = Array.from({ length: 500 }, (_, index) => index * 137);
    const long: Cues = { version: 1, duration_ms: 500 * 137, starts };
    for (const at of [0, 136, 137, 1000, 34_249, 34_250, 68_499]) {
      const naive = starts.reduce((best, start, index) => (start <= at ? index : best), 0);
      expect(segmentAt(long, at)).toBe(naive);
    }
  });
});

describe("timeOfSegment", () => {
  it("возвращает секунды начала фразы", () => {
    expect(timeOfSegment(CUES, 2)).toBe(4);
  });

  it("прижимает номер за пределами ленты к её краям", () => {
    expect(timeOfSegment(CUES, -3)).toBe(0);
    expect(timeOfSegment(CUES, 999)).toBe(9);
  });
});

describe("fetchCues", () => {
  it("читает ленту рабочей версии", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(CUES)))));
    await expect(fetchCues("/cues.json")).resolves.toEqual(CUES);
  });

  it("отвергает ленту чужой версии", async () => {
    const future = JSON.stringify({ ...CUES, version: 99 });
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(future))));
    await expect(fetchCues("/cues.json")).resolves.toBeNull();
  });

  it("молчит на отказе сети: без меток статью всё равно можно слушать", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("сеть"))));
    await expect(fetchCues("/cues.json")).resolves.toBeNull();
  });

  it("молчит на ответе с ошибкой", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response("", { status: 404 }))));
    await expect(fetchCues("/cues.json")).resolves.toBeNull();
  });
});
