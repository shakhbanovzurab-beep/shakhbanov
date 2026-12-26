/**
 * Бюджет размера клиентского JS.
 *
 * Регрессия размера не ломает сборку и не роняет тест: страница просто
 * становится медленнее, и заметить это можно лишь по полевым метрикам недели
 * спустя. Один статический импорт тяжёлой библиотеки в компоненте из общего
 * макета стоил здесь 82 килобайта на **каждой** странице — ровно тот случай,
 * который эта проверка ловит до слияния.
 *
 * Меряется то, что скачивает читатель, а не то, сколько кода лежит в сборке:
 *
 *  - **корневой вход** — скрипты, которые обязана получить любая страница;
 *    сюда приезжает всё, что импортировано в макете статически. Полифилы в
 *    счёт не идут: Next отдаёт их тегом `nomodule`, и современный браузер их
 *    не скачивает;
 *  - **вес страницы** — вход плюс собственные куски маршрута, по каждому
 *    маршруту отдельно. Это и есть цифра, которую чувствует читатель;
 *  - **самый крупный кусок** — так виден вендорный блоб, склеенный из десятка
 *    библиотек: он грузится целиком даже ради одной функции;
 *  - **тяжёлые библиотеки в корневом входе** — прямая проверка по имени: она
 *    называет виновника, тогда как превышенный на десять килобайт потолок
 *    заставляет искать его самому.
 *
 * Сумма всех кусков печатается, но выкат не останавливает. Прежде она была
 * жёстким потолком, и это оказалось ошибкой: сумма растёт от самого факта
 * появления нового раздела или виджета, хотя ни одна страница от этого не
 * тяжелеет — ленивые куски взаимоисключающие, и вместе их не скачивает никто.
 * Ворота, краснеющие без вреда для читателя, перестают читать, и настоящую
 * регрессию они пропустят.
 *
 * Размер — сжатый, потому что именно столько едет по сети; на диске цифры
 * втрое больше и ни о чём не говорят. Next 16 на Turbopack не печатает вес
 * маршрутов в таблице сборки и не пишет `app-build-manifest.json`, поэтому
 * куски маршрута берутся из его манифеста клиентских модулей
 * (`page_client-reference-manifest.js`), а вход — из `build-manifest.json`.
 *
 * Виджеты и формулы Leo подключены через `dynamic(() => import(...))` и в
 * манифест маршрута не попадают: их вес зависит от конкретной статьи, а не от
 * маршрута. Его меряет `scripts/page-weight.mjs` — в настоящем браузере, на
 * самой тяжёлой статье блога.
 */

import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { gzipSync } from "node:zlib";

const NEXT_DIR = join(process.cwd(), ".next");

/** Потолки в килобайтах сжатого JS. */
const BUDGET = {
  entry: Number(process.env.BUNDLE_BUDGET_ENTRY ?? 135),
  route: Number(process.env.BUNDLE_BUDGET_ROUTE ?? 250),
  chunk: Number(process.env.BUNDLE_BUDGET_CHUNK ?? 90),
};

/**
 * Библиотекам из этого списка в корневом входе делать нечего.
 *
 * KaTeX нужен только ответам агента, очистка HTML — только редактору
 * комментариев, клиент Redis — вообще лишь обработчику кэша на сервере.
 * Каждая уже приезжала туда по недосмотру, и каждая стоила килобайтов на
 * странице, где ею не пользуются.
 */
const FORBIDDEN_IN_ENTRY = [/katex/i, /dompurify/i, /createClient.{0,40}redis/i];

/** Сколько маршрутов показывать в отчёте: тяжёлые сверху, хвост неинтересен. */
const ROUTES_SHOWN = 6;

const CHUNK_RE = /static\/chunks\/[\w\-./]+?\.js/g;
const MANIFEST_SUFFIX = "_client-reference-manifest.js";

const kb = (bytes) => Math.round((bytes / 1024) * 10) / 10;

function gzipSize(path) {
  try {
    return gzipSync(readFileSync(path)).length;
  } catch {
    return 0;
  }
}

/** Все файлы под каталогом, рекурсивно, с фильтром по имени. */
function walk(dir, accept) {
  const found = [];
  let entries;
  try {
    entries = readdirSync(dir, { withFileTypes: true });
  } catch {
    return found;
  }
  for (const entry of entries) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) found.push(...walk(path, accept));
    else if (accept(entry.name)) found.push(path);
  }
  return found;
}

/**
 * Адрес маршрута из пути к его манифесту.
 *
 * Группы маршрутов — `(site)`, `(admin)` — в адрес не входят: это способ
 * разложить файлы, а не часть пути, по которому ходит читатель.
 */
function routeName(path) {
  const inside = relative(join(NEXT_DIR, "server", "app"), path).replace(MANIFEST_SUFFIX, "");
  const segments = inside
    .split("/")
    .slice(0, -1)
    .filter((part) => !part.startsWith("("));
  return `/${segments.join("/")}`;
}

let manifest;
try {
  manifest = JSON.parse(readFileSync(join(NEXT_DIR, "build-manifest.json"), "utf8"));
} catch {
  console.error("bundle-budget: нет .next/build-manifest.json — сборка не запускалась.");
  process.exit(1);
}

const entryFiles = (manifest.rootMainFiles ?? []).filter((file) => file.endsWith(".js"));
if (entryFiles.length === 0) {
  console.error("bundle-budget: в манифесте нет корневого входа — сборка не завершилась?");
  process.exit(1);
}
const entryBytes = entryFiles.reduce((total, file) => total + gzipSize(join(NEXT_DIR, file)), 0);

const all = walk(join(NEXT_DIR, "static"), (name) => name.endsWith(".js"))
  .map((path) => ({ path: relative(NEXT_DIR, path), bytes: gzipSize(path) }))
  .sort((a, b) => b.bytes - a.bytes);
if (all.length === 0) {
  console.error("bundle-budget: в .next/static нет скриптов — сборка не завершилась?");
  process.exit(1);
}

const totalBytes = all.reduce((sum, item) => sum + item.bytes, 0);
const largest = all[0];

// Вес страницы по маршрутам. Манифест маршрута — это JS с вкомпилированным
// JSON, и разбирать его как JSON нельзя: строка внутри экранирована дважды.
// Ссылки на куски достаются выражением — оно заведомо не пропустит нужный
// файл, а лишнего в манифесте нет.
const entrySet = new Set(entryFiles);
const routes = walk(join(NEXT_DIR, "server", "app"), (name) => name.endsWith(MANIFEST_SUFFIX))
  .map((path) => {
    const source = readFileSync(path, "utf8");
    const chunks = [...new Set(source.match(CHUNK_RE) ?? [])].filter(
      (chunk) => !entrySet.has(chunk),
    );
    const own = chunks.reduce((sum, chunk) => sum + gzipSize(join(NEXT_DIR, chunk)), 0);
    return { name: routeName(path), bytes: entryBytes + own };
  })
  .sort((a, b) => b.bytes - a.bytes);

console.log(`Корневой вход: ${kb(entryBytes)} КБ (потолок ${BUDGET.entry})`);
console.log(`Вес страницы по маршрутам (потолок ${BUDGET.route}):`);
for (const route of routes.slice(0, ROUTES_SHOWN)) {
  console.log(`  ${kb(route.bytes).toString().padStart(7)} КБ  ${route.name}`);
}
console.log(`Пять самых крупных кусков (потолок ${BUDGET.chunk}):`);
for (const item of all.slice(0, 5)) {
  console.log(`  ${kb(item.bytes).toString().padStart(7)} КБ  ${item.path}`);
}
// Справочно: сколько кода сборка содержит всего. Растёт с каждым разделом и
// каждым виджетом, поэтому потолка у неё нет — только след в журнале выкаток.
console.log(`Всего в сборке: ${kb(totalBytes)} КБ в ${all.length} файлах (справочно)`);

// Читаем вход целиком один раз: искать по каждому образцу отдельно незачем.
const entrySource = entryFiles
  .map((file) => {
    try {
      return readFileSync(join(NEXT_DIR, file), "utf8");
    } catch {
      return "";
    }
  })
  .join("\n");

const failures = [];
if (kb(entryBytes) > BUDGET.entry) {
  failures.push(`корневой вход ${kb(entryBytes)} КБ > ${BUDGET.entry} КБ`);
}
for (const route of routes.filter((item) => kb(item.bytes) > BUDGET.route)) {
  failures.push(`страница ${route.name} — ${kb(route.bytes)} КБ > ${BUDGET.route} КБ`);
}
if (kb(largest.bytes) > BUDGET.chunk) {
  failures.push(`кусок ${largest.path} — ${kb(largest.bytes)} КБ > ${BUDGET.chunk} КБ`);
}
for (const pattern of FORBIDDEN_IN_ENTRY.filter((item) => item.test(entrySource))) {
  failures.push(`в корневой вход попала библиотека по образцу ${pattern}`);
}

if (failures.length > 0) {
  console.error(`\nБюджет превышен:\n  ${failures.map((line) => `— ${line}`).join("\n  ")}`);
  process.exit(1);
}
console.log("\nБюджет соблюдён.");
