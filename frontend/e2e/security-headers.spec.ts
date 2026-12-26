import { expect, test } from "@playwright/test";

/**
 * Заголовки безопасности проверяются по сети, а не по коду.
 *
 * Их выставляют трое: Next в `headers()`, прокси в `proxy.ts` и Caddy. Любой
 * из них может перебить остальных, и увидеть это можно только в ответе,
 * который доехал до браузера. Прежняя политика содержимого, например,
 * существовала в коде, работала в режиме отчётов и требовала
 * `'unsafe-inline'` — то есть не остановила бы ту XSS, ради которой писалась.
 */
test.describe("заголовки", () => {
  test("страница приходит с политикой содержимого и одноразовым числом", async ({
    request,
  }) => {
    const response = await request.get("/");
    expect(response.status()).toBe(200);

    const csp = response.headers()["content-security-policy"] ?? "";
    expect(csp).toContain("'strict-dynamic'");
    expect(csp).toMatch(/script-src [^;]*'nonce-[a-f0-9]{16,}'/);
    expect(csp.split("; ").find((part) => part.startsWith("script-src"))).not.toContain(
      "unsafe-inline",
    );
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("frame-ancestors 'self'");
  });

  test("число различается между запросами", async ({ request }) => {
    const nonce = async () =>
      /'nonce-([a-f0-9]+)'/.exec((await request.get("/")).headers()["content-security-policy"] ?? "")?.[1];
    expect(await nonce()).not.toBe(await nonce());
  });

  test("остальные заголовки на месте", async ({ request }) => {
    const headers = (await request.get("/")).headers();
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
    // Не `same-origin`: окно входа Яндекс ID и VK ID открывает сама страница,
    // и строгий COOP обрывал его связь с формой входа.
    expect(headers["cross-origin-opener-policy"]).toBe("same-origin-allow-popups");
    expect(headers["x-frame-options"]).toBe("SAMEORIGIN");
  });

  test("страница токена Яндекса остаётся связанной с открывшим её окном", async ({ request }) => {
    const headers = (await request.get("/oauth/yandex")).headers();
    expect(headers["cross-origin-opener-policy"]).toBe("unsafe-none");
    expect(headers["x-robots-tag"]).toContain("noindex");
  });

  test("версия сервера наружу не светится", async ({ request }) => {
    const headers = (await request.get("/")).headers();
    expect(headers["x-powered-by"]).toBeUndefined();
    expect(headers["server"] ?? "").not.toMatch(/\d+\.\d+/);
  });
});

/**
 * Страница обязана работать при включённой политике.
 *
 * Проверка ловит то, ради чего политику и переписывали: нарушение не ломает
 * вёрстку заметно — просто перестаёт выполняться один скрипт, и интерактивная
 * часть страницы тихо умирает.
 */
test("на странице нет нарушений политики содержимого", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (message) => {
    const text = message.text();
    if (/Content Security Policy|Refused to (load|execute|apply)/i.test(text)) {
      violations.push(text);
    }
  });

  await page.goto("/");
  await page.waitForLoadState("networkidle");

  expect(violations).toEqual([]);
});
