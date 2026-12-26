/** Разбор Markdown для превью редактора статьи. */

export type PreviewBlock = {
  id: string;
  kind: "h1" | "h2" | "quote" | "code" | "p";
  text: string;
};

/**
 * Разбирает Markdown ровно настолько, насколько нужно превью.
 *
 * Это не полноценный парсер: настоящий HTML собирает бэкенд при сохранении.
 * Здесь достаточно узнать заголовки, цитату и блок кода, чтобы автор видел
 * структуру, а не «простыню» текста.
 */
export function parsePreview(markdown: string): PreviewBlock[] {
  const blocks: PreviewBlock[] = [];
  let codeLines: string[] | null = null;
  let lineNumber = 0;
  const push = (kind: PreviewBlock["kind"], text: string) => {
    blocks.push({ id: `${lineNumber}-${kind}`, kind, text });
  };

  for (const line of markdown.split("\n")) {
    lineNumber += 1;
    if (line.startsWith("```")) {
      if (codeLines) {
        push("code", codeLines.join("\n"));
        codeLines = null;
      } else {
        codeLines = [];
      }
      continue;
    }
    if (codeLines) {
      codeLines.push(line);
      continue;
    }
    if (line.startsWith("## ")) push("h2", line.slice(3));
    else if (line.startsWith("# ")) push("h1", line.slice(2));
    else if (line.startsWith("> ")) push("quote", line.slice(2));
    else if (line.trim()) push("p", line);
  }
  if (codeLines) push("code", codeLines.join("\n"));
  return blocks;
}
