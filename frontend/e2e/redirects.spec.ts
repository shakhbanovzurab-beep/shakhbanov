import { expect, test } from "@playwright/test";

/**
 * Переходы: один прыжок, и никаких цепочек.
 *
 * Цепочка из двух постоянных переходов запрещена стандартом проекта, и не по
 * вкусовым соображениям: поисковик, прошедший её, теряет часть накопленного
 * веса ссылки, а читатель — время на лишний обход сети.
 */
test.describe("канонические адреса", () => {
  test("слэш на конце снимается одним переходом", async ({ request }) => {
    const response = await request.get("/blog/", { maxRedirects: 0 });
    expect(response.status()).toBe(308);
    expect(response.headers()["location"]).toMatch(/\/blog$/);
  });

  test("заглавные буквы в слаге правятся одним переходом", async ({ request }) => {
    const response = await request.get("/blog/NeT-Takogo-Slaga/", { maxRedirects: 0 });
    // Обе правки — слэш и регистр — приезжают в одном ответе, а не двумя.
    expect([301, 308]).toContain(response.status());
    expect(response.headers()["location"]).toMatch(/\/blog\/net-takogo-slaga$/);
  });

  test("после перехода следующий ответ уже не переход", async ({ request }) => {
    const first = await request.get("/blog/", { maxRedirects: 0 });
    const target = first.headers()["location"];
    const second = await request.get(target, { maxRedirects: 0 });
    expect(second.status()).toBeLessThan(300);
  });
});
