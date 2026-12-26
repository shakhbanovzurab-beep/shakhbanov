/**
 * Подсветка кода в браузере.
 *
 * В статьях и в ответах Leo код красит Pygments на сервере, но код в
 * редакторе печатает читатель — ждать сервера на каждое нажатие нельзя.
 * Поэтому здесь свой разбор, а классы токенов те же, что у Pygments: палитра
 * берётся из темы сайта, и код в редакторе выглядит ровно как в статье.
 *
 * Разбор построчный и без состояния между строками: многострочные комментарии
 * встречаются в учебном коде редко, а перерисовка одной строки при каждом
 * нажатии обязана быть дешёвой.
 */

import type { CodeToken } from "@/features/leo/types";
import type { LabLanguage } from "../types";

const PYTHON_KEYWORDS = new Set([
  "and", "as", "assert", "break", "class", "continue", "def", "del", "elif",
  "else", "except", "finally", "for", "from", "global", "if", "import", "in",
  "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try",
  "while", "with", "yield", "async", "await", "match", "case",
]);

const PYTHON_CONSTANTS = new Set(["True", "False", "None", "self", "cls"]);

const PYTHON_BUILTINS = new Set([
  "print", "len", "range", "sum", "min", "max", "sorted", "reversed", "abs",
  "round", "int", "float", "str", "bool", "list", "dict", "set", "tuple",
  "enumerate", "zip", "map", "filter", "open", "input", "type", "isinstance",
]);

const SQL_KEYWORDS = new Set([
  "select", "from", "where", "group", "by", "having", "order", "limit",
  "offset", "join", "inner", "left", "right", "full", "outer", "cross", "on",
  "as", "and", "or", "not", "in", "is", "null", "like", "ilike", "between",
  "distinct", "case", "when", "then", "else", "end", "with", "union", "all",
  "asc", "desc", "exists", "insert", "update", "delete", "values", "set",
  "create", "table", "view", "primary", "key", "foreign", "references", "using",
]);

const SQL_FUNCTIONS = new Set([
  "count", "sum", "avg", "min", "max", "round", "coalesce", "nullif", "upper",
  "lower", "length", "trim", "concat", "extract", "cast", "substring", "now",
]);

/**
 * Классы Pygments, которыми пользуется тема сайта.
 *
 * Названия короткие и непрозрачные, зато совпадают с серверной подсветкой —
 * это единственная причина их использовать.
 */
const CLASS = {
  keyword: "k",
  constant: "kc",
  builtin: "nb",
  string: "s2",
  number: "mi",
  comment: "c1",
  function: "nf",
  name: "n",
  operator: "o",
  none: "",
} as const;

type Rule = { pattern: RegExp; cls: (match: string) => string };

/** Правила берутся по очереди с текущей позиции: побеждает первое подошедшее. */
function rulesFor(language: LabLanguage): Rule[] {
  if (language === "sql") {
    return [
      { pattern: /^--[^\n]*/, cls: () => CLASS.comment },
      { pattern: /^'(?:[^']|'')*'?/, cls: () => CLASS.string },
      { pattern: /^"[^"]*"?/, cls: () => CLASS.name },
      { pattern: /^\d+(?:\.\d+)?/, cls: () => CLASS.number },
      {
        pattern: /^[A-Za-z_][A-Za-z0-9_]*/,
        cls: (match) => {
          const word = match.toLowerCase();
          if (SQL_KEYWORDS.has(word)) return CLASS.keyword;
          if (SQL_FUNCTIONS.has(word)) return CLASS.function;
          return CLASS.name;
        },
      },
      { pattern: /^[=<>!+\-*/%|,;.()]+/, cls: () => CLASS.operator },
    ];
  }

  // Python и PySpark различаются только словарём имён, а он проверяется
  // по множествам — правила у них общие.
  return [
    { pattern: /^#[^\n]*/, cls: () => CLASS.comment },
    { pattern: /^[frbu]?'''(?:[\s\S]*?''')?/, cls: () => CLASS.string },
    { pattern: /^[frbu]?"""(?:[\s\S]*?""")?/, cls: () => CLASS.string },
    { pattern: /^[frbu]?'(?:\\.|[^'\\])*'?/, cls: () => CLASS.string },
    { pattern: /^[frbu]?"(?:\\.|[^"\\])*"?/, cls: () => CLASS.string },
    { pattern: /^\d+(?:\.\d+)?/, cls: () => CLASS.number },
    { pattern: /^@[A-Za-z_][A-Za-z0-9_]*/, cls: () => "nd" },
    {
      pattern: /^[A-Za-z_][A-Za-z0-9_]*/,
      cls: (match) => {
        if (PYTHON_KEYWORDS.has(match)) return CLASS.keyword;
        if (PYTHON_CONSTANTS.has(match)) return CLASS.constant;
        if (PYTHON_BUILTINS.has(match)) return CLASS.builtin;
        return CLASS.name;
      },
    },
    { pattern: /^[=<>!+\-*/%|&^~,;:.()[\]{}]+/, cls: () => CLASS.operator },
  ];
}

/** Разбирает одну строку на пары «класс — текст». */
function tokenizeLine(line: string, rules: Rule[]): CodeToken[] {
  const tokens: CodeToken[] = [];
  let rest = line;

  while (rest.length > 0) {
    const space = /^\s+/.exec(rest);
    if (space) {
      tokens.push([CLASS.none, space[0]]);
      rest = rest.slice(space[0].length);
      continue;
    }

    const matched = rules
      .map((item) => ({ item, match: item.pattern.exec(rest) }))
      .find((candidate) => candidate.match !== null);

    if (!matched?.match) {
      // Символ, не подошедший ни одному правилу, выводится как есть: падать
      // из-за незнакомого знака подсветка не должна.
      tokens.push([CLASS.none, rest[0]]);
      rest = rest.slice(1);
      continue;
    }

    const text = matched.match[0];
    // Имя перед скобкой — вызов функции: так его красит и Pygments.
    const isCall = /^[A-Za-z_]/.test(text) && /^\s*\(/.test(rest.slice(text.length));
    const cls = matched.item.cls(text);
    tokens.push([isCall && cls === CLASS.name ? CLASS.function : cls, text]);
    rest = rest.slice(text.length);
  }

  return tokens;
}

/** Разбирает код построчно — форма совпадает с токенами блоков Leo. */
export function highlight(code: string, language: LabLanguage): CodeToken[][] {
  const rules = rulesFor(language);
  return code.split("\n").map((line) => tokenizeLine(line, rules));
}
