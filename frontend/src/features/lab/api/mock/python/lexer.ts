/**
 * Лексер учебного Python.
 *
 * Отступы значимы, поэтому лексер выдаёт отдельные токены INDENT и DEDENT:
 * без них парсер не отличит тело цикла от следующей за ним строки. Внутри
 * скобок переводы строк игнорируются — так же, как в самом Python.
 */

export type PyTokenKind =
  | "name"
  | "number"
  | "string"
  | "fstring"
  | "op"
  | "newline"
  | "indent"
  | "dedent"
  | "eof";

export type PyToken = { kind: PyTokenKind; text: string; line: number };

export class PySyntaxError extends Error {
  constructor(
    message: string,
    readonly line: number,
  ) {
    super(message);
    this.name = "SyntaxError";
  }
}

const OPERATORS = [
  "**=", "//=", "...",
  "==", "!=", "<=", ">=", "//", "**", "+=", "-=", "*=", "/=", "%=", "->",
  "+", "-", "*", "/", "%", "(", ")", "[", "]", "{", "}", ",", ":", ".", "=", "<", ">",
];

const KEYWORDS = new Set([
  "and", "or", "not", "if", "elif", "else", "for", "while", "in", "is", "def",
  "return", "break", "continue", "pass", "True", "False", "None", "import",
  "from", "as", "lambda", "global", "del", "with", "try", "except", "finally", "raise",
]);

export function isKeyword(text: string): boolean {
  return KEYWORDS.has(text);
}

export function tokenizePython(source: string): PyToken[] {
  const tokens: PyToken[] = [];
  const indents: number[] = [0];
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  let depth = 0;
  let line = 0;

  while (line < lines.length) {
    const raw = lines[line];
    const number = line + 1;

    if (depth === 0) {
      // Пустые строки и комментарии не меняют структуру блоков.
      if (raw.trim() === "" || raw.trim().startsWith("#")) {
        line += 1;
        continue;
      }
      const width = raw.length - raw.trimStart().length;
      if (raw.slice(0, width).includes("\t")) {
        throw new PySyntaxError("отступ табуляцией — используйте пробелы", number);
      }
      const current = indents[indents.length - 1];
      if (width > current) {
        indents.push(width);
        tokens.push({ kind: "indent", text: "", line: number });
      } else if (width < current) {
        while (indents.length > 1 && width < indents[indents.length - 1]) {
          indents.pop();
          tokens.push({ kind: "dedent", text: "", line: number });
        }
        if (width !== indents[indents.length - 1]) {
          throw new PySyntaxError("отступ не совпадает ни с одним уровнем", number);
        }
      }
    }

    let i = depth === 0 ? raw.length - raw.trimStart().length : 0;

    while (i < raw.length) {
      const ch = raw[i];

      if (ch === " " || ch === "\t") {
        i += 1;
        continue;
      }
      if (ch === "#") break;

      // Строка, в том числе f-строка: разбор её кусков — забота парсера.
      const prefix = /^([fF]?)(['"])/.exec(raw.slice(i));
      if (prefix) {
        const quote = prefix[2];
        const start = i + prefix[1].length + 1;
        let j = start;
        let value = "";
        for (;;) {
          if (j >= raw.length) throw new PySyntaxError("не закрыта строка", number);
          if (raw[j] === "\\") {
            const escaped = raw[j + 1];
            value +=
              escaped === "n" ? "\n" : escaped === "t" ? "\t" : escaped === "\\" ? "\\" : escaped;
            j += 2;
            continue;
          }
          if (raw[j] === quote) break;
          value += raw[j];
          j += 1;
        }
        tokens.push({ kind: prefix[1] ? "fstring" : "string", text: value, line: number });
        i = j + 1;
        continue;
      }

      if (/[0-9]/.test(ch) || (ch === "." && /[0-9]/.test(raw[i + 1] ?? ""))) {
        let j = i;
        while (j < raw.length && /[0-9._]/.test(raw[j])) j += 1;
        tokens.push({ kind: "number", text: raw.slice(i, j).replace(/_/g, ""), line: number });
        i = j;
        continue;
      }

      if (/[A-Za-z_]/.test(ch)) {
        let j = i;
        while (j < raw.length && /[A-Za-z0-9_]/.test(raw[j])) j += 1;
        tokens.push({ kind: "name", text: raw.slice(i, j), line: number });
        i = j;
        continue;
      }

      const operator = OPERATORS.find((candidate) => raw.startsWith(candidate, i));
      if (!operator) throw new PySyntaxError(`непонятный символ «${ch}»`, number);
      if ("([{".includes(operator)) depth += 1;
      if (")]}".includes(operator)) depth = Math.max(0, depth - 1);
      tokens.push({ kind: "op", text: operator, line: number });
      i += operator.length;
      continue;
    }

    if (depth === 0) tokens.push({ kind: "newline", text: "", line: number });
    line += 1;
  }

  const last = lines.length;
  while (indents.length > 1) {
    indents.pop();
    tokens.push({ kind: "dedent", text: "", line: last });
  }
  tokens.push({ kind: "eof", text: "", line: last });
  return tokens;
}
