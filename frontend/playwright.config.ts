import { defineConfig, devices } from "@playwright/test";

/**
 * Сквозные проверки против поднятого стека.
 *
 * Здесь живёт класс дефектов, невидимый юнит-тестам: заголовки ответа,
 * порядок переходов, работа страницы после гидратации. Юнит-тест проверяет
 * `proxy()` как функцию — но не то, что Next вообще позвал её на этом
 * маршруте и что политика содержимого доехала до браузера.
 *
 * Адрес задаётся снаружи: локально это `next start`, в CI — тот же стек через
 * прокси, что проверяют контракты SEO.
 */
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["list"]] : [["list"]],
  use: {
    baseURL: BASE_URL,
    trace: "on-first-retry",
    // Скриншот только при падении: он нужен, чтобы понять причину, а не чтобы
    // копиться гигабайтами удачных прогонов.
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
});
