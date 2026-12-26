/** Имена колонок результата и разрешение ссылок на них в ORDER BY. */

import type { Expr, SelectStmt } from "./ast";
import { SqlRuntimeError } from "./memory";

export function columnName(expr: Expr, alias: string | null, index: number): string {
  if (alias) return alias;
  if (expr.kind === "col") return expr.name;
  if (expr.kind === "call") return expr.name.toLowerCase();
  return `column${index + 1}`;
}

/**
 * Выражение из ORDER BY / GROUP BY, записанное псевдонимом или номером.
 *
 * `ORDER BY 2` и `ORDER BY films_count` — самые частые формы в учебных
 * запросах, и без них ответ на задание пришлось бы переписывать.
 */
export function resolveOutput(
  expr: Expr,
  columns: SelectStmt["columns"],
  names: string[],
): Expr {
  if (expr.kind === "num" && Number.isInteger(expr.value)) {
    const target = columns[expr.value - 1];
    if (!target) throw new SqlRuntimeError(`нет колонки номер ${expr.value}`);
    return target.expr;
  }
  if (expr.kind === "col" && expr.table === null) {
    const index = names.findIndex((name) => name.toLowerCase() === expr.name.toLowerCase());
    if (index >= 0 && columns[index].alias) return columns[index].expr;
  }
  return expr;
}
