/**
 * Лексер учебного SQL.
 *
 * Мок исполняет запросы читателя по-настоящему, а не сверяет их со списком
 * заготовок: только так задание «напишите запрос» имеет смысл до появления
 * настоящего PostgreSQL. Поэтому здесь честный лексер, а не разбор регулярками.
 */

export type TokenKind = "word" | "number" | "string" | "punct" | "eof";

export type Token = {
  kind: TokenKind;
  /** Текст как в запросе: нужен в сообщениях об ошибке. */
  text: string;
  /** Слово в верхнем регистре — сравнивать ключевые слова удобнее так. */
  upper: string;
  /** Позиция в запросе: по ней ошибка указывает на место. */
  at: number;
};

/** Ошибка разбора с позицией: интерфейс показывает её как SyntaxError. */
export class SqlSyntaxError extends Error {
  constructor(
    message: string,
    readonly at: number,
  ) {
    super(message);
    this.name = "SqlSyntaxError";
  }
}

const PUNCT_2 = new Set(["<=", ">=", "<>", "!=", "||", "::"]);
const PUNCT_1 = new Set(["(", ")", ",", ".", "*", "+", "-", "/", "%", "=", "<", ">", ";"]);

function isWordStart(ch: string): boolean {
  return /[A-Za-z_Ѐ-ӿ]/.test(ch);
}

function isWordPart(ch: string): boolean {
  return /[A-Za-z0-9_$Ѐ-ӿ]/.test(ch);
}

export function tokenize(sql: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;

  const push = (kind: TokenKind, text: string, at: number) =>
    tokens.push({ kind, text, upper: text.toUpperCase(), at });

  while (i < sql.length) {
    const ch = sql[i];

    if (/\s/.test(ch)) {
      i += 1;
      continue;
    }

    // Комментарии: строчный `--` и блочный `/* */`. Оба встречаются в
    // учебных запросах, и падать на них нельзя.
    if (ch === "-" && sql[i + 1] === "-") {
      while (i < sql.length && sql[i] !== "\n") i += 1;
      continue;
    }
    if (ch === "/" && sql[i + 1] === "*") {
      const end = sql.indexOf("*/", i + 2);
      if (end < 0) throw new SqlSyntaxError("не закрыт комментарий /*", i);
      i = end + 2;
      continue;
    }

    if (ch === "'") {
      let value = "";
      let j = i + 1;
      for (;;) {
        if (j >= sql.length) throw new SqlSyntaxError("не закрыта строка в кавычках", i);
        if (sql[j] === "'") {
          // Удвоенная кавычка внутри строки — это одна кавычка.
          if (sql[j + 1] === "'") {
            value += "'";
            j += 2;
            continue;
          }
          break;
        }
        value += sql[j];
        j += 1;
      }
      tokens.push({ kind: "string", text: value, upper: value, at: i });
      i = j + 1;
      continue;
    }

    // Идентификатор в двойных кавычках сохраняет регистр — как в PostgreSQL.
    if (ch === '"') {
      const end = sql.indexOf('"', i + 1);
      if (end < 0) throw new SqlSyntaxError("не закрыт идентификатор в кавычках", i);
      const name = sql.slice(i + 1, end);
      tokens.push({ kind: "word", text: name, upper: name, at: i });
      i = end + 1;
      continue;
    }

    if (/[0-9]/.test(ch) || (ch === "." && /[0-9]/.test(sql[i + 1] ?? ""))) {
      let j = i;
      while (j < sql.length && /[0-9.]/.test(sql[j])) j += 1;
      push("number", sql.slice(i, j), i);
      i = j;
      continue;
    }

    if (isWordStart(ch)) {
      let j = i;
      while (j < sql.length && isWordPart(sql[j])) j += 1;
      push("word", sql.slice(i, j), i);
      i = j;
      continue;
    }

    const two = sql.slice(i, i + 2);
    if (PUNCT_2.has(two)) {
      push("punct", two, i);
      i += 2;
      continue;
    }
    if (PUNCT_1.has(ch)) {
      push("punct", ch, i);
      i += 1;
      continue;
    }

    throw new SqlSyntaxError(`непонятный символ «${ch}»`, i);
  }

  push("eof", "", sql.length);
  return tokens;
}
