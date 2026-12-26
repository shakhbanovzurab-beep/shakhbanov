import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { normalizePath } from "./redirects";

/**
 * Свежий экземпляр модуля на каждый случай: карта живёт в памяти процесса, и
 * состояние одного теста иначе доезжало бы до следующего.
 */
async function freshModule() {
  vi.resetModules();
  return import("./redirects");
}

/** Ответ API карты переезда. */
function rules(...items: { old_path: string; new_path: string | null; status: number }[]) {
  return { ok: true, json: async () => items } as Response;
}

/**
 * Карта переезда стоит на горячем пути каждого запроса, поэтому проверяем два
 * свойства: она не зовёт API на каждый адрес и не роняет запрос, когда API
 * недоступен. Второе — сценарий дня переключения DNS, когда фронтенд уже
 * поднят, а бэкенд ещё нет.
 */
describe("findRedirect", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    // Не эпоха: при `Date.now() === 0` начальный `loadedAt` совпал бы с
    // текущим временем и карта выглядела бы только что загруженной.
    vi.setSystemTime(new Date("2026-09-03T10:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("находит правило и не ходит в API повторно, пока карта свежая", async () => {
    const fetchMock = vi.fn(async () =>
      rules({ old_path: "/old", new_path: "/blog/new", status: 301 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { findRedirect } = await freshModule();

    expect(await findRedirect("/old")).toEqual({
      old_path: "/old",
      new_path: "/blog/new",
      status: 301,
    });
    // Слэш на конце и заглавные буквы ведут к тому же правилу — без второго
    // перехода, который запрещён стандартом проекта.
    expect(await findRedirect("/old/")).not.toBeNull();
    expect(await findRedirect("/OLD")).not.toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("обновляет карту после истечения срока", async () => {
    const fetchMock = vi.fn(async () => rules({ old_path: "/x", new_path: "/y", status: 301 }));
    vi.stubGlobal("fetch", fetchMock);
    const { findRedirect } = await freshModule();

    await findRedirect("/x");
    vi.advanceTimersByTime(120_000);
    await findRedirect("/x");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("не роняет запрос, когда API недоступен", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("connect ECONNREFUSED");
      }),
    );
    const { findRedirect } = await freshModule();
    await expect(findRedirect("/anything")).resolves.toBeNull();
  });

  it("не запускает по загрузке на каждый параллельный запрос", async () => {
    const fetchMock = vi.fn(async () => rules({ old_path: "/p", new_path: "/q", status: 301 }));
    vi.stubGlobal("fetch", fetchMock);
    const { findRedirect } = await freshModule();

    await Promise.all([findRedirect("/p"), findRedirect("/p"), findRedirect("/p")]);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("normalizePath", () => {
  it.each([
    ["/about/", "/about"],
    ["/about///", "/about"],
    ["/", "/"],
    ["/blog/post", "/blog/post"],
  ])("%s → %s", (raw, expected) => {
    expect(normalizePath(raw)).toBe(expected);
  });
});
