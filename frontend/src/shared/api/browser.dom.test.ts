import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "./browser";

/**
 * Продление сессии — самая незаметная и самая дорогая часть клиента.
 *
 * Access-токен живёт четверть часа, refresh лежит в httpOnly-cookie. Пока
 * обмена второго на первый не было, читатель, оставивший вкладку открытой,
 * молча превращался в гостя при живой сессии в cookie. Здесь проверяется не
 * «вызывается ли fetch», а три свойства, каждое из которых стоило бы
 * инцидента: одна попытка, один запрос обновления на всех, отсутствие
 * бесконечного круга.
 */

type Call = { url: string; init?: RequestInit };

function stubFetch(handler: (call: Call) => Response) {
  const calls: Call[] = [];
  const fetchMock = vi.fn((url: string | URL | Request, init?: RequestInit) => {
    const call = { url: String(url), init };
    calls.push(call);
    return Promise.resolve(handler(call));
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

function json(status: number, body: unknown = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  vi.resetModules();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("клиент API в браузере", () => {
  it("после 401 обновляет сессию и повторяет запрос один раз", async () => {
    let attempts = 0;
    const calls = stubFetch((call) => {
      if (call.url.endsWith("/auth/refresh")) return json(200, { access_token: "new" });
      attempts += 1;
      return attempts === 1 ? json(401, {}) : json(200, { ok: true });
    });

    const result = await api<{ ok: boolean }>("/me");

    expect(result).toEqual({ ok: true });
    expect(calls.map((call) => call.url)).toEqual([
      "/api/v1/me?locale=ru",
      "/api/v1/auth/refresh",
      "/api/v1/me?locale=ru",
    ]);
  });

  it("второй 401 подряд означает выход, а не новый круг", async () => {
    const calls = stubFetch((call) =>
      call.url.endsWith("/auth/refresh") ? json(200, {}) : json(401, {}),
    );

    await expect(api("/me")).rejects.toBeInstanceOf(ApiError);
    // Ровно три обращения: запрос, обновление, повтор. Четвёртого быть не
    // должно — иначе истёкшая сессия крутила бы ротацию бесконечно.
    expect(calls).toHaveLength(3);
  });

  it("не обновляет сессию, когда обновление само отказало", async () => {
    const calls = stubFetch((call) =>
      call.url.endsWith("/auth/refresh") ? json(401, {}) : json(401, {}),
    );

    await expect(api("/me")).rejects.toBeInstanceOf(ApiError);

    expect(calls.map((call) => call.url)).toEqual([
      "/api/v1/me?locale=ru",
      "/api/v1/auth/refresh",
    ]);
  });

  it("на десять параллельных отказов приходится одно обновление", async () => {
    let refreshes = 0;
    const seen = new Set<string>();
    stubFetch((call) => {
      if (call.url.endsWith("/auth/refresh")) {
        refreshes += 1;
        return json(200, {});
      }
      // Первый заход каждого адреса отвечает 401, второй — успехом.
      if (seen.has(call.url)) return json(200, { ok: true });
      seen.add(call.url);
      return json(401, {});
    });

    await Promise.all(Array.from({ length: 10 }, (_, index) => api(`/me/${index}`)));

    // Ротация отзывает прежний refresh-токен: десять параллельных обновлений
    // означали бы девять отказов и погашенную сессию как «повторно
    // использованную».
    expect(refreshes).toBe(1);
  });

  it("переносит код ошибки и Retry-After из ответа сервера", async () => {
    stubFetch(
      () =>
        new Response(JSON.stringify({ error: { code: "rate_limited", message: "Слишком часто" } }), {
          status: 429,
          headers: { "content-type": "application/json", "retry-after": "42" },
        }),
    );

    const error = await api("/me").catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).code).toBe("rate_limited");
    expect((error as ApiError).retryAfter).toBe(42);
    expect((error as ApiError).message).toBe("Слишком часто");
  });

  it("204 не пытается разобрать пустое тело", async () => {
    stubFetch(() => new Response(null, { status: 204 }));

    await expect(api("/notes/1")).resolves.toBeUndefined();
  });
});
