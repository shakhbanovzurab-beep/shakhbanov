/** Условия фильтра и агрегаты учебного Spark. */

import type { CellValue } from "../../../types";
import type { LakeRow } from "../datasets/lake-data";
import { number, splitTop, unquote } from "./chain";
import { SparkError } from "./frame";

/**
 * Условие `filter`.
 *
 * Разбираются обе формы, которыми пишут в учебниках: строка на SQL
 * (`"status = 500"`) и выражение с колонками (`col("status") == 500`).
 */
export function makePredicate(raw: string): (row: LakeRow) => boolean {
  const text = unquote(raw)
    .replace(/(?:F\.)?col\(([^)]*)\)/g, (_, name: string) => unquote(name))
    .replace(/["']/g, "'");

  const byAmpersand = splitTop(text, "&");
  const conditions = (byAmpersand.length > 1 ? byAmpersand : text.split(/\s+and\s+/i)).map(
    (part) => part.replace(/^\(+|\)+$/g, "").trim(),
  );

  const checks = conditions.map((condition) => {
    const match = /^([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|>=|<=|>|<|=)\s*(.+)$/.exec(condition);
    if (!match) {
      throw new SparkError("AnalysisException", `не понимаю условие «${condition}»`);
    }
    const [, column, operator, rightRaw] = match;
    const right = rightRaw.replace(/'/g, "").trim();
    const rightNumber = Number(right);
    const numeric = right !== "" && !Number.isNaN(rightNumber);

    return (row: LakeRow): boolean => {
      if (!(column in row)) {
        throw new SparkError("AnalysisException", `нет колонки «${column}»`);
      }
      const value = row[column];
      const left: string | number = numeric ? number(value) : String(value);
      const target: string | number = numeric ? rightNumber : right;
      switch (operator) {
        case "=":
        case "==":
          return left === target;
        case "!=":
          return left !== target;
        case ">":
          return left > target;
        case ">=":
          return left >= target;
        case "<":
          return left < target;
        default:
          return left <= target;
      }
    };
  });

  return (row) => checks.every((check) => check(row));
}

// --- Агрегаты ------------------------------------------------------------

export type Aggregation = { name: string; fn: string; column: string };

export function parseAggregation(raw: string): Aggregation {
  const alias = /\.alias\(([^)]*)\)\s*$/.exec(raw);
  const body = alias ? raw.slice(0, alias.index) : raw;
  const call = /(?:F\.)?(countDistinct|count|sum|avg|mean|min|max)\s*\(([^)]*)\)/.exec(body);
  if (!call) throw new SparkError("AnalysisException", `не понимаю агрегат «${raw}»`);

  const fn = call[1] === "mean" ? "avg" : call[1];
  const column = unquote(call[2]) || "*";
  const name = alias ? unquote(alias[1]) : `${fn}(${column})`;
  return { name, fn, column };
}

export function applyAggregation(aggregation: Aggregation, rows: LakeRow[]): CellValue {
  if (aggregation.fn === "count") return rows.length;
  const values = rows
    .map((row) => row[aggregation.column])
    .filter((value): value is number | string | boolean => value !== null);

  if (aggregation.fn === "countDistinct") return new Set(values.map(String)).size;
  if (values.length === 0) return null;

  const numbers = values.map(number);
  const total = numbers.reduce((sum, value) => sum + value, 0);
  switch (aggregation.fn) {
    case "sum":
      return Number(total.toFixed(4));
    case "avg":
      return Number((total / numbers.length).toFixed(4));
    case "min":
      return Math.min(...numbers);
    default:
      return Math.max(...numbers);
  }
}

// --- Выполнение плана ----------------------------------------------------
