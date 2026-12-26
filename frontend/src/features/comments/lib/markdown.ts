/**
 * Разметка редактора обратно в Markdown.
 *
 * Читатель правит текст видимым: полужирный выглядит полужирным. Хранит и
 * проверяет бэкенд по-прежнему Markdown — он же уходит в модерацию и в базу,
 * поэтому содержимое поля переводится сюда перед отправкой.
 *
 * Разбирается ровно то, что редактор умеет создавать: выделение, ссылка, код,
 * заголовки и списки. Всё остальное — например, вставленная из буфера чужая
 * вёрстка — сводится к тексту: комментарий не место для произвольного HTML.
 */

/** Символы, которые иначе превратились бы в разметку сами по себе. */
const ESCAPED = /[\\*[\]`]/g;

/** Префикс строки для блочных тегов; пустой — обычный абзац. */
const BLOCKS: Record<string, string> = {
  H1: "# ",
  H2: "## ",
  H3: "### ",
  P: "",
  DIV: "",
  BLOCKQUOTE: "> ",
};

function escape(text: string): string {
  return text.replace(ESCAPED, (char) => `\\${char}`);
}

/** Текст узла вместе с выделением, ссылками и кодом. */
function inline(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return escape(node.nodeValue ?? "");
  if (!(node instanceof HTMLElement)) return "";

  const inner = Array.from(node.childNodes).map(inline).join("");

  switch (node.tagName) {
    case "BR":
      return "\n";
    case "STRONG":
    case "B":
      return inner.trim() ? `**${inner}**` : inner;
    case "EM":
    case "I":
      return inner.trim() ? `*${inner}*` : inner;
    case "CODE":
      return inner.trim() ? `\`${inner}\`` : inner;
    case "A": {
      const href = node.getAttribute("href");
      return href && inner.trim() ? `[${inner}](${href})` : inner;
    }
    default:
      return inner;
  }
}

/** Пункты списка: маркер зависит от того, нумерованный он или нет. */
function list(node: HTMLElement): string {
  const ordered = node.tagName === "OL";
  let number = 0;
  return Array.from(node.children)
    .flatMap((item) => {
      if (item.tagName !== "LI") return [];
      number += 1;
      return [`${ordered ? `${number}.` : "-"} ${inline(item).trim()}`];
    })
    .join("\n");
}

/** Один блок разметки: абзац, заголовок или список. */
function block(node: Node): string {
  if (!(node instanceof HTMLElement)) return inline(node);
  if (node.tagName === "UL" || node.tagName === "OL") return list(node);

  const prefix = BLOCKS[node.tagName];
  const text = inline(node);
  // Пустой div редактор оставляет на месте убранной строки — это перевод
  // строки, а не абзац из пробелов.
  if (!text.trim()) return "";
  return `${prefix ?? ""}${text}`;
}

/**
 * Блочный ли это узел, то есть начинает ли он новый абзац.
 *
 * Всё остальное — текст, `<b>`, `<i>`, `<code>`, ссылки, `<br>` — инлайн:
 * `execCommand` оборачивает выделение прямо среди текстовых узлов, без
 * абзаца-обёртки, и такие соседи принадлежат одной строке.
 */
function isBlock(node: Node): node is HTMLElement {
  return (
    node instanceof HTMLElement &&
    (node.tagName in BLOCKS || node.tagName === "UL" || node.tagName === "OL")
  );
}

/** Содержимое редактора в виде Markdown. */
export function toMarkdown(root: HTMLElement): string {
  const parts: string[] = [];
  // Инлайновые соседи копятся здесь и уходят в один абзац: иначе выделенное
  // слово стало бы отдельным блоком и разорвало фразу на середине.
  let run: Node[] = [];

  const flush = (): void => {
    const text = run.map(inline).join("");
    run = [];
    if (text.trim()) parts.push(text);
  };

  for (const node of Array.from(root.childNodes)) {
    if (!isBlock(node)) {
      run.push(node);
      continue;
    }
    flush();
    const text = block(node);
    if (text.trim()) parts.push(text);
  }
  flush();

  // Подряд идущие <br> дали бы больше пустых строк, чем нужно абзацу.
  return parts
    .join("\n\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}
