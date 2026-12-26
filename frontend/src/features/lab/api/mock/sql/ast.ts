/** Дерево разбора учебного SQL. Отдельным файлом: его читают и парсер, и вычислитель. */

export type Expr =
  | { kind: "num"; value: number }
  | { kind: "str"; value: string }
  | { kind: "null" }
  | { kind: "bool"; value: boolean }
  | { kind: "col"; table: string | null; name: string }
  | { kind: "star"; table: string | null }
  | { kind: "unary"; op: "not" | "-"; arg: Expr }
  | { kind: "binary"; op: BinaryOp; left: Expr; right: Expr }
  | { kind: "call"; name: string; args: Expr[]; distinct: boolean }
  | { kind: "case"; whens: { when: Expr; then: Expr }[]; fallback: Expr | null }
  | { kind: "in"; arg: Expr; list: Expr[]; query: SelectStmt | null; negated: boolean }
  | { kind: "between"; arg: Expr; low: Expr; high: Expr; negated: boolean }
  | { kind: "isnull"; arg: Expr; negated: boolean }
  | { kind: "like"; arg: Expr; pattern: Expr; negated: boolean; insensitive: boolean }
  /** Скалярный подзапрос: берётся первая колонка первой строки. */
  | { kind: "subquery"; query: SelectStmt }
  | { kind: "exists"; query: SelectStmt; negated: boolean };

export type BinaryOp =
  | "+"
  | "-"
  | "*"
  | "/"
  | "%"
  | "||"
  | "="
  | "<>"
  | "<"
  | "<="
  | ">"
  | ">="
  | "and"
  | "or";

export type Source =
  | { kind: "table"; name: string; alias: string | null }
  | { kind: "subquery"; query: SelectStmt; alias: string };

export type Join = {
  type: "inner" | "left" | "right" | "cross";
  source: Source;
  on: Expr | null;
};

export type SelectStmt = {
  with: { name: string; query: SelectStmt }[];
  distinct: boolean;
  columns: { expr: Expr; alias: string | null }[];
  from: Source | null;
  joins: Join[];
  where: Expr | null;
  groupBy: Expr[];
  having: Expr | null;
  orderBy: { expr: Expr; direction: "asc" | "desc"; nullsLast: boolean }[];
  limit: number | null;
  offset: number | null;
};

/** Агрегаты знает и парсер (для группировки), и вычислитель. */
export const AGGREGATES = new Set(["COUNT", "SUM", "AVG", "MIN", "MAX", "STRING_AGG", "ARRAY_AGG"]);

/** Есть ли в выражении агрегат — от этого зависит, группировать ли выдачу. */
export function hasAggregate(expr: Expr): boolean {
  switch (expr.kind) {
    case "call":
      return AGGREGATES.has(expr.name.toUpperCase()) || expr.args.some(hasAggregate);
    case "unary":
      return hasAggregate(expr.arg);
    case "binary":
      return hasAggregate(expr.left) || hasAggregate(expr.right);
    case "case":
      return (
        expr.whens.some((branch) => hasAggregate(branch.when) || hasAggregate(branch.then)) ||
        (expr.fallback !== null && hasAggregate(expr.fallback))
      );
    case "in":
      return hasAggregate(expr.arg) || expr.list.some(hasAggregate);
    case "between":
      return hasAggregate(expr.arg) || hasAggregate(expr.low) || hasAggregate(expr.high);
    case "isnull":
      return hasAggregate(expr.arg);
    case "like":
      return hasAggregate(expr.arg) || hasAggregate(expr.pattern);
    default:
      return false;
  }
}
