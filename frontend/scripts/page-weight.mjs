/**
 * Вес настоящей страницы: сколько байт скачивает браузер.
 *
 * `bundle-budget.mjs` считает код маршрута — то, что Next объявляет в
 * манифесте. Виджеты статьи и формулы Leo туда не попадают: они подключены
 * через `dynamic(() => import(...))` и грузятся, когда появляются на экране.
 * То есть вес статьи зависит не от маршрута, а от того, что автор в неё
 * вложил, и узнать его можно только одним способом — открыть страницу.
 *
 * Поэтому здесь поднимается собранное приложение и настоящий Chromium,
 * страница открывается целиком, и складывается всё, что приехало по сети.
 * Мерится свежая сборка, а не живой сайт: смысл проверки в том, чтобы
 * увидеть регрессию до выкатки, а не после.
 *
 * Статья берётся самая тяжёлая из `content/posts` — с наибольшим числом
 * виджетов. Она и есть верхняя граница: если помещается она, поместится
 * любая.
 *
 *   npm run weight
 *
 * Данные для страниц приложение берёт из API: адрес задаётся
 * `API_INTERNAL_URL`, как и при сборке.
 */

import { spawn } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { chromium } from "playwright";

const PORT = Number(process.env.PAGE_WEIGHT_PORT ?? 3100);
const BASE = `http://127.0.0.1:${PORT}`;

/**
 * Потолок веса страницы в килобайтах, как её видит браузер.
 *
 * Взят от нынешнего максимума с запасом: самая тяжёлая статья блога — урок с
 * двенадцатью виджетами — весит 244 КБ JS. Цифра не вечная: когда виджетов в
 * библиотеке станет втрое больше, её пересматривают осознанно и записывают,
 * почему, — а не двигают в тот день, когда она впервые покраснела.
 */
const BUDGET = Number(process.env.PAGE_WEIGHT_BUDGET ?? 300);

const CONTENT_DIR = process.env.CONTENT_DIR ?? join(process.cwd(), "..", "content", "posts");

/** Сколько ждать, пока поднимется приложение, — по полсекунды за попытку. */
const READY_ATTEMPTS = 120;
const READY_PAUSE_MS = 500;

/** Пауза после загрузки: ленивый кусок виджета приезжает уже после `load`. */
const SETTLE_MS = 2000;
const NAV_TIMEOUT_MS = 60_000;

const kb = (bytes) => Math.round((bytes / 1024) * 10) / 10;

/**
 * Самая тяжёлая статья блога — та, где больше всего виджетов.
 *
 * Считаются оба вида. Директива `::: widget` — очевидный; запускаемый блок
 * ```python run — тоже виджет, просто объявленный оградой кода, и разбор
 * Markdown превращает его в такой же якорь. Пока здесь стояла одна директива,
 * проверка выбирала не ту статью: у разбора линейной регрессии десять досок и
 * тринадцать блоков кода, то есть двадцать три виджета против двенадцати у
 * урока о векторах, а мерили всё равно урок.
 *
 * Английские версии пропускаются: они живут под префиксом языка, а верхнюю
 * границу веса задаёт русская — виджеты в паре одни и те же.
 */
function heaviestArticle() {
  let best = null;
  for (const name of readdirSync(CONTENT_DIR)) {
    if (!name.endsWith(".md") || name.endsWith(".en.md")) continue;
    const text = readFileSync(join(CONTENT_DIR, name), "utf8");
    const slug = /^slug:\s*(\S+)/m.exec(text)?.[1];
    if (!slug) continue;
    const widgets =
      (text.match(/^::: widget /gm) ?? []).length +
      (text.match(/^```python run\b/gm) ?? []).length;
    if (best === null || widgets > best.widgets) best = { slug, widgets };
  }
  return best;
}

async function waitForServer() {
  for (let attempt = 0; attempt < READY_ATTEMPTS; attempt += 1) {
    try {
      const response = await fetch(`${BASE}/`, { signal: AbortSignal.timeout(4000) });
      if (response.status < 500) return true;
    } catch {
      // Приложение ещё не слушает порт — это нормально, ждём дальше.
    }
    await new Promise((resolve) => setTimeout(resolve, READY_PAUSE_MS));
  }
  return false;
}

/** Открывает страницу и складывает всё, что приехало по сети. */
async function measure(browser, path) {
  const page = await browser.newPage();
  const pending = [];
  page.on("requestfinished", (request) => {
    pending.push(
      request
        .sizes()
        .then((sizes) => ({ type: request.resourceType(), bytes: sizes.responseBodySize }))
        .catch(() => null),
    );
  });

  await page.goto(`${BASE}${path}`, { waitUntil: "load", timeout: NAV_TIMEOUT_MS });
  await page.waitForTimeout(SETTLE_MS);
  const parts = (await Promise.all(pending)).filter(Boolean);
  await page.close();

  const sum = (kind) =>
    parts.filter((item) => kind === null || item.type === kind).reduce((s, i) => s + i.bytes, 0);
  return { path, js: sum("script"), total: sum(null) };
}

const article = heaviestArticle();
const paths = ["/", "/blog", ...(article ? [`/blog/${article.slug}`] : [])];

const server = spawn("node_modules/.bin/next", ["start", "--port", String(PORT)], {
  stdio: "ignore",
  detached: true,
  env: process.env,
});

const stop = () => {
  try {
    process.kill(-server.pid, "SIGTERM");
  } catch {
    // Уже умер — значит, останавливать нечего.
  }
};
process.on("exit", stop);

let failures = [];
let browser;
try {
  if (!(await waitForServer())) {
    console.error(`page-weight: приложение не поднялось на ${BASE} — сборка не запускалась?`);
    process.exit(1);
  }

  browser = await chromium.launch();
  console.log(`Вес страницы в браузере (потолок ${BUDGET} КБ):`);
  if (article) {
    console.log(`  самая тяжёлая статья: ${article.slug}, виджетов — ${article.widgets}`);
  }
  for (const path of paths) {
    const result = await measure(browser, path);
    console.log(
      `  ${kb(result.js).toString().padStart(7)} КБ JS  ` +
        `(всего ${kb(result.total)} КБ)  ${result.path}`,
    );
    if (kb(result.js) > BUDGET) {
      failures.push(`${result.path} — ${kb(result.js)} КБ JS > ${BUDGET} КБ`);
    }
  }
} finally {
  await browser?.close();
  stop();
}

if (failures.length > 0) {
  console.error(`\nВес страницы превышен:\n  ${failures.map((line) => `— ${line}`).join("\n  ")}`);
  process.exit(1);
}
console.log("\nВес страницы в норме.");
