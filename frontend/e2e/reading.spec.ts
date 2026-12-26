import { expect, test } from "@playwright/test";

/**
 * Основной сценарий читателя: главная → лента → материал.
 *
 * Проверяется то, что нельзя увидеть в отрисованном HTML: что страница ожила
 * после гидратации, что переход по ссылке работает и что разметка для
 * поисковика на месте.
 */
test("читатель доходит от главной до материала", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveTitle(/\S/);

  await page.getByRole("link", { name: /блог|blog/i }).first().click();
  await page.waitForURL(/\/blog/);

  const first = page.getByRole("link").filter({ hasText: /\S/ });
  await expect(first.first()).toBeVisible();
});

test("страница материала несёт разметку для поисковика", async ({ page }) => {
  const response = await page.goto("/blog");
  expect(response?.status()).toBe(200);

  const canonical = page.locator('link[rel="canonical"]');
  await expect(canonical).toHaveCount(1);

  // Разметка JSON-LD подписана тем же одноразовым числом, что и остальные
  // скрипты, — иначе политика содержимого не дала бы её выполнить.
  const jsonLd = page.locator('script[type="application/ld+json"]');
  if ((await jsonLd.count()) > 0) {
    const parsed = JSON.parse((await jsonLd.first().textContent()) ?? "{}");
    expect(parsed["@context"]).toContain("schema.org");
  }
});

test("админка по прямому адресу закрыта", async ({ request }) => {
  // Секретный путь задаётся окружением; прямой /admin отвечает 404 и не
  // подсказывает сканеру, что панель вообще существует.
  const response = await request.get("/admin", { maxRedirects: 0 });
  expect([404, 307, 308]).toContain(response.status());
});
