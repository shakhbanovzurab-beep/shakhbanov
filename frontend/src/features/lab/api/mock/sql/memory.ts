/** Таблицы учебной базы в памяти, области вычисления и сравнение значений. */

import type { CellValue, TableColumn } from "../../../types";

/** Ошибка выполнения — не разбора: неизвестная таблица, колонка, функция. */
export class SqlRuntimeError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SqlRuntimeError";
  }
}

export type Row = Record<string, CellValue>;

/** Таблица учебной базы: имена колонок отдельно, чтобы `SELECT *` знал порядок. */
export type MemoryTable = { columns: string[]; rows: Row[] };

export type MemoryDatabase = Map<string, MemoryTable>;

export type QueryResult = { columns: TableColumn[]; rows: CellValue[][] };

/**
 * Строка на этапе вычисления: значения разложены по псевдонимам источников.
 *
 * Хранить их плоско нельзя — `film.title` и `actor.title` в одном JOIN
 * затёрли бы друг друга, а неоднозначность надо не терять, а показывать.
 */
export type Scope = Map<string, Row>;

export type Context = {
  scope: Scope;
  /** Строки группы: заполнены только при вычислении агрегатов. */
  group: Scope[] | null;
  db: MemoryDatabase;
};

export const MAX_ROWS = 5000;

export function truthy(value: CellValue): boolean {
  return value === true || value === 1;
}

function isNumeric(value: CellValue): value is number {
  return typeof value === "number";
}

/** Числовое значение с приведением строк — как в PostgreSQL при сравнении. */
export function toNumber(value: CellValue): number | null {
  if (typeof value === "number") return value;
  if (typeof value === "boolean") return value ? 1 : 0;
  if (typeof value === "string" && value.trim() !== "" && !Number.isNaN(Number(value))) {
    return Number(value);
  }
  return null;
}

export function compare(left: CellValue, right: CellValue): number {
  if (isNumeric(left) && isNumeric(right)) return left - right;
  const a = toNumber(left);
  const b = toNumber(right);
  if (a !== null && b !== null) return a - b;
  return String(left).localeCompare(String(right), "ru");
}

/** Шаблон LIKE переводится в регулярное выражение: `%` → `.*`, `_` → `.`. */
export function likeToRegExp(pattern: string, insensitive: boolean): RegExp {
  const body = pattern.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/%/g, ".*").replace(/_/g, ".");
  return new RegExp(`^${body}$`, insensitive ? "iu" : "u");
}

export function equals(left: CellValue, right: CellValue): boolean {
  if (left === null || right === null) return false;
  if (isNumeric(left) || isNumeric(right)) {
    const a = toNumber(left);
    const b = toNumber(right);
    if (a !== null && b !== null) return a === b;
  }
  return left === right;
}
