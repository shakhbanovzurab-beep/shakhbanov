import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/**
 * Каждый класс, которым размечены доски статьи, должен быть описан в стилях.
 *
 * Тест написан по следу настоящей поломки. Правка соседнего блока в
 * `globals.css` вырезала вместе с собой стили перетаскивания, карты и границы
 * данных: срез шёл от одного комментария до другого, а между ними успело
 * оказаться лишнее. Потерю никто не заметил — сборка не падает от отсутствия
 * правила, тесты досок проверяют поведение, а не вид. Обнаружилась она на
 * скриншоте читателя: прозрачная зона захвата под точкой стала чёрной, потому
 * что `fill: transparent` для неё исчез.
 *
 * Отсюда и проверка: класс в разметке без правила в стилях — это либо
 * забытое правило, либо забытый класс, и оба случая стоит увидеть до выката.
 */

const WIDGETS = join(process.cwd(), "src/features/posts/components/widgets");
const STYLES = join(process.cwd(), "src/app/globals.css");

/** Классы досок: свои префиксы, чтобы не тянуть сюда классы Tailwind. */
const OWNED = /^(mtb|knn|gd|lr|art-runnable|art-math)/;

/** Все файлы разметки досок, включая вложенные семейства. */
function widgetFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) return widgetFiles(path);
    return entry.isFile() && entry.name.endsWith(".tsx") && !entry.name.includes(".test.")
      ? [path]
      : [];
  });
}

/** Имена классов из `className="…"` — и из шаблонных строк тоже. */
function classesOf(source: string): Set<string> {
  const found = new Set<string>();
  for (const match of source.matchAll(/className=(?:"([^"]*)"|\{`([^`]*)`\})/g)) {
    for (const name of (match[1] ?? match[2] ?? "").split(/[\s$]+/)) {
      if (OWNED.test(name)) found.add(name);
    }
  }
  return found;
}

describe("стили досок", () => {
  const css = readFileSync(STYLES, "utf8");
  const files = widgetFiles(WIDGETS);

  it("находит разметку досок", () => {
    expect(files.length).toBeGreaterThan(5);
  });

  for (const file of files) {
    const source = readFileSync(file, "utf8");
    const classes = [...classesOf(source)];
    if (classes.length === 0) continue;

    it(`описывает все классы из ${file.slice(file.lastIndexOf("/") + 1)}`, () => {
      const missing = classes.filter((name) => !css.includes(`.${name}`));
      expect(missing).toEqual([]);
    });
  }
});
