import { expect, test, type Page } from "@playwright/test";

/**
 * Окно входа вместо страницы входа.
 *
 * Здесь то, чего не видит юнит-тест: перехват маршрута `@modal/(.)auth`
 * вместе с языковым переписыванием `/en/*` в прокси, то, что страница под
 * окном остаётся живой, и то, что телефон не скачивает видео.
 */

const VIDEO = /\/media\/auth\/mountain\.(webm|mp4)$/;

/** Клиентский переход ко входу — так, как его делает шапка сайта. */
async function openFromHeader(page: Page, home: string) {
  await page.goto(home);
  const marker = await page.locator("#content h1").first().innerText();
  await page.locator('header a[href$="/auth"]').first().click();
  return marker;
}

for (const [home, auth] of [
  ["/", "/auth"],
  ["/en", "/en/auth"],
] as const) {
  test(`${auth}: клиентский переход открывает окно поверх страницы`, async ({ page }) => {
    const marker = await openFromHeader(page, home);
    await page.waitForURL((url) => url.pathname === auth);

    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await expect(page.locator("#auth-email")).toBeFocused();
    // Под окном — та же страница, с которой пришли, а не пустая страница входа.
    await expect(page.locator("#content h1").first()).toHaveText(marker);
    await expect(page.locator("#content #auth-email")).toHaveCount(0);

    await page.keyboard.press("Escape");
    await page.waitForURL((url) => url.pathname === home);
    await expect(dialog).toHaveCount(0);
  });
}

test("прямая загрузка /auth — то же окно, закрытое от индекса", async ({ page }) => {
  const response = await page.goto("/auth?next=%2Fblog");
  expect(response?.status()).toBe(200);
  await expect(page.getByRole("dialog", { name: /войдите/i })).toBeVisible();
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);

  await page.getByRole("button", { name: "Закрыть" }).last().click();
  await page.waitForURL((url) => url.pathname === "/blog");
});

test("/en/auth говорит только по-английски", async ({ page }) => {
  await page.goto("/en/auth");
  await expect(page.getByRole("dialog")).toBeVisible();
  const text = await page.getByRole("dialog").innerText();
  expect(text).not.toMatch(/[а-яё]/i);
});

test("видео скачивает только широкий экран", async ({ page, isMobile }) => {
  const requested: string[] = [];
  page.on("request", (request) => {
    if (VIDEO.test(new URL(request.url()).pathname)) requested.push(request.url());
  });
  await page.goto("/auth");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.waitForTimeout(1000);
  if (isMobile) expect(requested).toEqual([]);
  else expect(requested.length).toBeGreaterThan(0);
});
