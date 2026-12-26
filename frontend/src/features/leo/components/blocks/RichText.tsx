import type { ReactNode } from "react";

import { keyed } from "@/features/leo/lib/keyed";

import { InlineMarkdown } from "./InlineMarkdown";

/** Маркированный пункт: «- », «* » или «• ». */
const BULLET = /^\s*[-*•]\s+/;
/** Нумерованный пункт: «1. » или «1) ». */
const ORDERED = /^\s*\d{1,3}[.)]\s+/;

type Chunk =
  | { kind: "paragraph"; lines: string[] }
  | { kind: "list"; ordered: boolean; items: string[] };

/**
 * Режет текст на абзацы и списки.
 *
 * Список начинается там, где строка открывается маркером, и кончается на
 * первой строке без него. Пустая строка закрывает и абзац, и список.
 */
function chunk(text: string): Chunk[] {
  const chunks: Chunk[] = [];

  for (const line of text.split("\n")) {
    const last = chunks.at(-1);

    if (!line.trim()) {
      // Пустая строка обрывает текущий кусок, но своего не создаёт.
      if (last) chunks.push({ kind: "paragraph", lines: [] });
      continue;
    }

    const ordered = ORDERED.test(line);
    const item = ordered || BULLET.test(line);

    if (item) {
      const content = line.replace(ordered ? ORDERED : BULLET, "");
      if (last?.kind === "list" && last.ordered === ordered) last.items.push(content);
      else chunks.push({ kind: "list", ordered, items: [content] });
      continue;
    }

    if (last?.kind === "paragraph") last.lines.push(line);
    else chunks.push({ kind: "paragraph", lines: [line] });
  }

  return chunks.filter((item) => (item.kind === "list" ? item.items : item.lines).length > 0);
}

/** Абзацы, списки и строчная разметка ответа Leo. */
export function RichText({ text }: { text: string }): ReactNode {
  const chunks = chunk(text);

  return keyed(chunks, (item) =>
    item.kind === "list" ? `list:${item.items[0]}` : `p:${item.lines[0]}`,
  ).map(({ key, item }) =>
    item.kind === "list" ? (
      <List key={key} chunk={item} />
    ) : (
      <p key={key} className="whitespace-pre-wrap">
        <InlineMarkdown text={item.lines.join("\n")} />
      </p>
    ),
  );
}

/** Список: маркеры рисует браузер, отступ задан слева. */
function List({ chunk: list }: { chunk: Extract<Chunk, { kind: "list" }> }) {
  const className = list.ordered
    ? "list-decimal space-y-1 pl-[22px]"
    : "list-disc space-y-1 pl-[22px] marker:opacity-45";

  const items = keyed(list.items, (item) => item).map(({ key, item }) => (
    <li key={key}>
      <InlineMarkdown text={item} />
    </li>
  ));

  return list.ordered ? (
    <ol className={className}>{items}</ol>
  ) : (
    <ul className={className}>{items}</ul>
  );
}
