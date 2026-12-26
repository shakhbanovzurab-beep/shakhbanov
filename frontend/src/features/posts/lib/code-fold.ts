/**
 * Память о свёрнутых блоках кода.
 *
 * Состояние сугубо читательское и на сервере не нужно, поэтому живёт в
 * localStorage: ключ — путь страницы, значение — номера свёрнутых блоков в
 * порядке их следования в статье.
 */

/** Версия в ключе: формат значения может поменяться, старое читать нельзя. */
export const CODE_FOLD_KEY = "shk-code-folded.v1";

/** Сколько страниц помним: без ограничения запись росла бы бесконечно. */
const MAX_PAGES = 20;

type FoldMap = Record<string, number[]>;

function readMap(): FoldMap {
  try {
    const raw = localStorage.getItem(CODE_FOLD_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    return typeof parsed === "object" && parsed !== null ? (parsed as FoldMap) : {};
  } catch {
    // Приватный режим или испорченное значение: начинаем с чистого листа.
    return {};
  }
}

/** Запоминает, какие блоки свёрнуты на текущей странице. */
export function saveFolded(path: string, indexes: number[]): void {
  const map = readMap();
  if (indexes.length > 0) map[path] = indexes;
  else delete map[path];

  // Свежие страницы в конце: лишние отбрасываем с начала.
  const paths = Object.keys(map);
  for (const stale of paths.slice(0, Math.max(0, paths.length - MAX_PAGES))) {
    delete map[stale];
  }

  try {
    localStorage.setItem(CODE_FOLD_KEY, JSON.stringify(map));
  } catch {
    // Записать не удалось — состояние просто не переживёт перезагрузку.
  }
}
