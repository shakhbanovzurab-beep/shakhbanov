/** Разбор markdown ячейки ноутбука на блоки — в данные, а не в HTML. */

export type Chunk =
  | { kind: "heading"; level: 1 | 2 | 3 | 4; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "code"; language: string; source: string }
  | { kind: "quote"; text: string }
  | { kind: "list"; ordered: boolean; items: { text: string; depth: number }[] }
  | { kind: "table"; head: string[]; rows: string[][] }
  | { kind: "image"; alt: string; src: string }
  | { kind: "rule" };

const HEADING = /^(#{1,4})\s+(.*)$/;

const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;

const QUOTE = /^>\s?(.*)$/;

const BULLET = /^(\s*)[-*+]\s+(.*)$/;

const ORDERED = /^(\s*)\d{1,3}[.)]\s+(.*)$/;

const IMAGE = /^!\[([^\]]*)\]\(([^)\s]+)\)$/;

const FENCE = /^```\s*([A-Za-z+#]*)\s*$/;

const TABLE_ROW = /^\s*\|(.+)\|\s*$/;

const TABLE_SPLIT = /^\s*\|?[\s:|-]+\|[\s:|-]*$/;

/** Ячейки строки таблицы без внешних палок. */
function tableCells(line: string): string[] {
  return line
    .replace(/^\s*\|/, "")
    .replace(/\|\s*$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

/** Ссылки только на безопасные схемы: `javascript:` картинкой не станет. */
function safeSrc(src: string): string | null {
  if (src.startsWith("/") || src.startsWith("data:image/")) return src;
  return /^https?:\/\//i.test(src) ? src : null;
}

/**
 * Режет текст на блоки.
 *
 * Разбор построчный и одним проходом: вложенных структур, кроме списков,
 * markdown ячейки не знает, а списки различаются отступом, который можно
 * посчитать на месте.
 */
export function parse(source: string): Chunk[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const chunks: Chunk[] = [];
  let paragraph: string[] = [];
  let quote: string[] = [];

  const flushParagraph = (): void => {
    if (paragraph.length > 0) chunks.push({ kind: "paragraph", text: paragraph.join("\n") });
    paragraph = [];
  };
  const flushQuote = (): void => {
    if (quote.length > 0) chunks.push({ kind: "quote", text: quote.join("\n") });
    quote = [];
  };
  const flush = (): void => {
    flushParagraph();
    flushQuote();
  };

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];

    const fence = FENCE.exec(line);
    if (fence) {
      flush();
      const body: string[] = [];
      index += 1;
      while (index < lines.length && !/^```/.test(lines[index])) {
        body.push(lines[index]);
        index += 1;
      }
      chunks.push({ kind: "code", language: fence[1] || "python", source: body.join("\n") });
      continue;
    }

    if (line.trim() === "") {
      flush();
      continue;
    }

    if (RULE.test(line)) {
      flush();
      chunks.push({ kind: "rule" });
      continue;
    }

    const heading = HEADING.exec(line);
    if (heading) {
      flush();
      chunks.push({
        kind: "heading",
        level: heading[1].length as 1 | 2 | 3 | 4,
        text: heading[2],
      });
      continue;
    }

    const image = IMAGE.exec(line.trim());
    if (image) {
      flush();
      const src = safeSrc(image[2]);
      if (src) chunks.push({ kind: "image", alt: image[1], src });
      continue;
    }

    const quoted = QUOTE.exec(line);
    if (quoted) {
      flushParagraph();
      quote.push(quoted[1]);
      continue;
    }
    flushQuote();

    // Таблица: строка из палок, под ней разделитель. Без разделителя это
    // обычный абзац — так же считает и Colab.
    if (TABLE_ROW.test(line) && TABLE_SPLIT.test(lines[index + 1] ?? "")) {
      flush();
      const head = tableCells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && TABLE_ROW.test(lines[index])) {
        rows.push(tableCells(lines[index]));
        index += 1;
      }
      index -= 1;
      chunks.push({ kind: "table", head, rows });
      continue;
    }

    const bullet = BULLET.exec(line);
    const ordered = ORDERED.exec(line);
    if (bullet || ordered) {
      flushParagraph();
      const match = (bullet ?? ordered)!;
      const item = { text: match[2], depth: Math.min(2, Math.floor(match[1].length / 2)) };
      const last = chunks.at(-1);
      if (last?.kind === "list" && last.ordered === Boolean(ordered)) last.items.push(item);
      else chunks.push({ kind: "list", ordered: Boolean(ordered), items: [item] });
      continue;
    }

    paragraph.push(line);
  }

  flush();
  return chunks;
}
