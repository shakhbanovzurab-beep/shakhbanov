/**
 * Карта переезда адресов со старой платформы.
 *
 * Живёт в памяти процесса и обновляется по времени. Правил — сотни, меняются
 * они в день переключения DNS, и запрос к API на каждый входящий адрес
 * превратил бы карту переезда в зависимость на горячем пути всего сайта.
 *
 * Ошибка загрузки не роняет запрос: карта остаётся прежней, а на холодном
 * старте — пустой. Сайт без карты переезда работает; сайт, где каждая
 * страница ждёт недоступный API, — нет.
 */

/** Правило в том виде, в каком его отдаёт API. */
export type RedirectRule = {
  old_path: string;
  new_path: string | null;
  status: number;
};

const API = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
// Карта лежит в корне рядом с robots.txt и sitemap.xml, а не под /api/v1:
// это такой же машинный формат, и роутер SEO целиком смонтирован в корень.
// Снаружи путь не проксируется — карту читает только этот процесс.
const SOURCE = "/redirects";
/** Как долго карта считается свежей. День переключения переживёт и минуту. */
const TTL_MS = 60_000;
/** Сколько ждать API: карта не стоит того, чтобы задерживать выдачу страницы. */
const TIMEOUT_MS = 2_000;

let cache = new Map<string, RedirectRule>();
let loadedAt = 0;
let inflight: Promise<void> | null = null;

/**
 * Путь в той форме, в которой хранятся правила.
 *
 * Старые адреса проиндексированы со слэшем на конце, новая
 * платформа живёт без него. Обе формы приводятся к одной до поиска: иначе
 * `/about-me/` получил бы сперва 308 на форму без слэша и только потом 301 на
 * новый адрес — цепочка из двух переходов, запрещённая стандартом проекта.
 */
export function normalizePath(pathname: string): string {
  let path = pathname;
  while (path.length > 1 && path.endsWith("/")) path = path.slice(0, -1);
  return path === "" ? "/" : path;
}

async function load(): Promise<void> {
  try {
    const response = await fetch(`${API}${SOURCE}`, {
      signal: AbortSignal.timeout(TIMEOUT_MS),
      cache: "no-store",
    });
    if (!response.ok) return;
    const rules = (await response.json()) as RedirectRule[];
    cache = new Map(rules.map((rule) => [rule.old_path, rule]));
  } catch {
    // Карта осталась прежней. Молчание намеренное: middleware выполняется на
    // каждом запросе, и запись в лог о недоступном API забила бы его целиком.
  } finally {
    loadedAt = Date.now();
  }
}

/** Карта переезда, обновлённая не позже, чем TTL назад. */
async function rules(): Promise<Map<string, RedirectRule>> {
  if (Date.now() - loadedAt < TTL_MS) return cache;
  // Одна загрузка на процесс, а не по одной на каждый параллельный запрос.
  inflight ??= load().finally(() => {
    inflight = null;
  });
  await inflight;
  return cache;
}

/**
 * Правило для входящего адреса или `null`.
 *
 * Поиск идёт и по точной форме, и по строчной: старые адреса записаны
 * строчными, а ссылка с заглавными буквами приходит из писем и копипасты.
 * Без второй попытки такой адрес сначала приводился бы к строчному виду
 * отдельным переходом — снова цепочка.
 */
export async function findRedirect(pathname: string): Promise<RedirectRule | null> {
  const path = normalizePath(pathname);
  const map = await rules();
  return map.get(path) ?? map.get(path.toLowerCase()) ?? null;
}
