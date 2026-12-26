/**
 * Как показать товар: формат файла для метки и значка, описание — списком.
 */

const ARCHIVES = new Set(["zip", "tar", "gz", "tgz", "7z", "rar", "bz2", "xz"]);

/** Расширение файла для метки «ZIP-архив» и значка; нет расширения — null. */
export function fileFormat(fileName: string | null): { label: string; archive: boolean } | null {
  const match = fileName?.match(/\.([a-z0-9]{1,6})$/i);
  if (!match) return null;
  const ext = match[1].toLowerCase();
  return { label: ext.toUpperCase(), archive: ARCHIVES.has(ext) };
}

/**
 * Пункты описания: каждая непустая строка — пункт, маркер «-» или «•» в
 * начале строки снимается. Описание одной строкой остаётся абзацем.
 */
export function summaryPoints(summary: string): string[] {
  return summary
    .split("\n")
    .map((line) => line.replace(/^\s*[-•*]\s*/, "").trim())
    .filter(Boolean);
}
