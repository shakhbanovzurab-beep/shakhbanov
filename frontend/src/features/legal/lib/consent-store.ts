/**
 * Выбор читателя по необязательным cookie: что разрешено и когда.
 *
 * Лежит в localStorage, а не в cookie: серверу он не нужен — скрипты
 * счётчиков грузит браузер и только после согласия. Запись версионирована и
 * помнит, о каких категориях читателя спрашивали: подключили новый вид
 * сервисов — вопрос задаётся заново, а молчание по новой категории
 * согласием не считается.
 */

import type { ConsentCategory } from "./trackers";

/** Редакция формы согласия; меняется вместе с текстом, который читатель видит. */
// 2 — в «Статистику» вошли Google Tag Manager и GA4 (09.10.2026): согласие,
// данное на Метрику, не распространяется на передачу данных Google.
const CONSENT_VERSION = 2;
/** Версия и в ключе: запись по старой редакции не читается вовсе, и вопрос задаётся заново. */
const STORAGE_KEY = `shk-consent.v${CONSENT_VERSION}`;

export type ConsentRecord = {
  version: number;
  /** Категории, по которым читатель высказался — да или нет. */
  asked: ConsentCategory[];
  granted: ConsentCategory[];
  /** Время выбора в ISO: по нему видно, какую редакцию документов он застал. */
  at: string;
};

let cache: ConsentRecord | null | undefined;
const listeners = new Set<() => void>();

function parse(raw: string | null): ConsentRecord | null {
  if (raw === null) return null;
  try {
    const value = JSON.parse(raw) as Partial<ConsentRecord>;
    if (value.version !== CONSENT_VERSION) return null;
    if (!Array.isArray(value.asked) || !Array.isArray(value.granted)) return null;
    return {
      version: value.version,
      asked: value.asked,
      granted: value.granted,
      at: String(value.at),
    };
  } catch {
    return null;
  }
}

export function subscribeConsent(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Текущая запись; null — читатель ещё не выбирал (или выбирал по старой редакции). */
export function readConsent(): ConsentRecord | null {
  if (cache === undefined) {
    try {
      cache = parse(localStorage.getItem(STORAGE_KEY));
    } catch {
      // Хранилище запрещено: выбора нет, значит, и согласия нет.
      cache = null;
    }
  }
  return cache;
}

/** На сервере выбора нет никогда: до гидратации ни один счётчик не грузится. */
export function serverConsent(): ConsentRecord | null {
  return null;
}

/** Не спрашивали хотя бы по одной из категорий, где есть подключённый сервис. */
export function needsAnswer(record: ConsentRecord | null, active: readonly ConsentCategory[]): boolean {
  const asked = new Set(record?.asked);
  return active.some((category) => !asked.has(category));
}

export function isGranted(record: ConsentRecord | null, category: ConsentCategory): boolean {
  return new Set(record?.granted).has(category);
}

/**
 * Сохраняет ответ по категориям `asked`. Ответы по другим категориям, данные
 * раньше, не теряются: читатель, отказавшийся от рекламы, не должен
 * отказываться заново, когда добавится аналитика.
 */
export function saveConsent(asked: readonly ConsentCategory[], granted: readonly ConsentCategory[]): void {
  const previous = readConsent();
  const answered = new Set(asked);
  const allowed = new Set(granted);
  const withdrawn = previous?.granted.some((c) => answered.has(c) && !allowed.has(c)) ?? false;
  const keep = (list: readonly ConsentCategory[]) => list.filter((c) => !answered.has(c));
  const record: ConsentRecord = {
    version: CONSENT_VERSION,
    asked: [...keep(previous?.asked ?? []), ...asked],
    granted: [...keep(previous?.granted ?? []), ...granted],
    at: new Date().toISOString(),
  };
  cache = record;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(record));
  } catch {
    // Не записалось — выбор действует до конца визита, и это честнее, чем
    // считать согласие данным навсегда.
  }
  for (const listener of listeners) listener();
  if (withdrawn) forgetTrackers();
}

/** Cookie счётчиков: Метрики (`_ym*`, `yandex*`) и GA4 (`_ga*`, `_gid`, `_gat*`). */
const TRACKER_COOKIE = /^(_ym|yandex|_ga|_gid|_gat)/;

/**
 * Отзыв согласия: cookie уже загруженного счётчика стираются, страница
 * перезагружается. Выгрузить скрипт из живой страницы нельзя, а оставить его
 * работать после «нет» — значит продолжать обработку без основания.
 *
 * GA4 ставит cookie на домен верхнего уровня (`.shakhbanov.org`), а не на
 * хост страницы, поэтому стирается и он: иначе на `www` или тестовом
 * поддомене идентификатор Google пережил бы отзыв.
 */
function forgetTrackers(): void {
  const host = location.hostname;
  const site = host.split(".").slice(-2).join(".");
  const domains = new Set(["", `; domain=${host}`, `; domain=.${host}`, `; domain=.${site}`]);
  for (const pair of document.cookie.split(";")) {
    const name = pair.split("=")[0]?.trim() ?? "";
    if (!TRACKER_COOKIE.test(name)) continue;
    for (const domain of domains) {
      document.cookie = `${name}=; Max-Age=0; path=/${domain}`;
    }
  }
  location.reload();
}
