/** Разбор цепочки вызовов датафрейма: шаги, аргументы, перенос строк. */

import type { CellValue } from "../../../types";

export type Step = { method: string; args: string[] };

/** Делит текст по разделителю верхнего уровня — скобки и строки не режутся. */
export function splitTop(text: string, separator: string): string[] {
  const parts: string[] = [];
  let depth = 0;
  let quote: string | null = null;
  let current = "";

  for (const ch of text) {
    if (quote) {
      current += ch;
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      current += ch;
      continue;
    }
    if ("([{".includes(ch)) depth += 1;
    if (")]}".includes(ch)) depth -= 1;
    if (ch === separator && depth === 0) {
      parts.push(current.trim());
      current = "";
      continue;
    }
    current += ch;
  }
  if (current.trim() !== "") parts.push(current.trim());
  return parts;
}

/** Позиция скобки, закрывающей открытую на `from`; -1, если её нет. */
function closingParen(text: string, from: number): number {
  let depth = 0;
  let quote: string | null = null;

  for (let i = from; i < text.length; i += 1) {
    const ch = text[i];
    if (quote) {
      if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      continue;
    }
    if (ch === "(") depth += 1;
    if (ch === ")") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** Разбирает `.a(x).b(y)` в список шагов. */
function parseSteps(text: string): Step[] {
  return splitTop(text, ".").map((part) => {
    const match = /^([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$/.exec(part);
    if (!match) return { method: part.trim(), args: [] };
    return { method: match[1], args: splitTop(match[2], ",") };
  });
}

/**
 * Разбирает `a.b(x).c(y)` на голову и шаги.
 *
 * Цепочку принято брать в скобки, чтобы переносить по строкам, — и тогда
 * терминальный вызов дописывают снаружи: `(df.filter(...).groupBy(...)).show()`.
 * Поэтому ведущая группа в скобках разбирается отдельно, а хвост после неё
 * дописывается к её же шагам.
 */
export function parseChain(expression: string): { head: string; steps: Step[] } {
  const text = expression.trim();

  if (text.startsWith("(")) {
    const end = closingParen(text, 0);
    if (end > 0) {
      const inner = parseChain(text.slice(1, end));
      const tail = text.slice(end + 1).trim();
      const rest = tail.startsWith(".") ? parseSteps(tail.slice(1)) : [];
      return { head: inner.head, steps: [...inner.steps, ...rest] };
    }
  }

  const parts = splitTop(text, ".");
  return { head: parts[0] ?? "", steps: parseSteps(parts.slice(1).join(".")) };
}

export function unquote(text: string): string {
  const trimmed = text.trim();
  return /^['"]/.test(trimmed) ? trimmed.slice(1, -1) : trimmed;
}

export function number(value: CellValue): number {
  return typeof value === "number" ? value : Number(value);
}

/** Снимает обёртки `F.col("x")` и `col("x")`, оставляя имя колонки. */
export function columnName(raw: string): string {
  return unquote(raw.replace(/(?:F\.)?col\(([^)]*)\)/, "$1").trim());
}

// --- Условия фильтра -----------------------------------------------------

/**
 * Склеивает перенесённые строки цепочки в одну.
 *
 * Длинные цепочки пишут в столбик — с обратным слэшем или в скобках, начиная
 * строку с точки. Без склейки каждая такая строка выглядела бы отдельным
 * выражением, и разбор ломался бы на первом же красиво отформатированном коде.
 */
export function joinContinuations(source: string): string[] {
  const joined = source
    .replace(/\\\s*\n/g, " ")
    .replace(/\(\s*\n\s*/g, "(")
    .replace(/\n\s*\)/g, ")")
    .replace(/\n\s*\./g, ".");

  return joined
    .split("\n")
    .map((line) => line.replace(/#.*$/, "").trim())
    .filter((line) => line !== "");
}
