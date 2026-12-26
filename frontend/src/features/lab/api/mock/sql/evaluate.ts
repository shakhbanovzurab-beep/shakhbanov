/** Вычисление выражений учебного SQL: ссылки на колонки, операторы, вызовы и подзапросы. */

import type { CellValue } from "../../../types";
import { AGGREGATES, type Expr, type SelectStmt } from "./ast";
import { aggregate, scalarFunction } from "./functions";
import {
  compare,
  type Context,
  equals,
  likeToRegExp,
  type MemoryDatabase,
  type QueryResult,
  type Scope,
  SqlRuntimeError,
  truthy,
} from "./memory";

/**
 * Исполнитель запроса для подзапросов внутри выражений.
 *
 * Выражение может содержать подзапрос, а запрос состоит из выражений:
 * вычислитель и исполнитель взаимно рекурсивны. Чтобы модули не
 * импортировали друг друга по кругу, исполнитель регистрирует себя здесь при
 * загрузке своего модуля (`execute.ts`), а вычислитель зовёт его по ссылке.
 */
let runSelect: (statement: SelectStmt, database: MemoryDatabase) => QueryResult = () => {
  throw new SqlRuntimeError("исполнитель запросов не подключён");
};

/** Подключает исполнитель запроса. Зовётся один раз — модулем `execute.ts`. */
export function bindSelect(run: typeof runSelect): void {
  runSelect = run;
}

/** Ищет колонку по всем источникам строки, ругаясь на неоднозначность. */
function lookup(scope: Scope, table: string | null, name: string): CellValue {
  if (table !== null) {
    const row = scope.get(table.toLowerCase());
    if (!row) throw new SqlRuntimeError(`нет источника «${table}» в этом запросе`);
    if (!(name.toLowerCase() in row)) {
      throw new SqlRuntimeError(`в «${table}» нет колонки «${name}»`);
    }
    return row[name.toLowerCase()];
  }

  const key = name.toLowerCase();
  const found: CellValue[] = [];
  const owners: string[] = [];
  for (const [alias, row] of scope) {
    if (key in row) {
      found.push(row[key]);
      owners.push(alias);
    }
  }
  if (found.length === 0) throw new SqlRuntimeError(`неизвестная колонка «${name}»`);
  if (found.length > 1) {
    throw new SqlRuntimeError(
      `колонка «${name}» есть в ${owners.join(" и ")} — уточните имя таблицы`,
    );
  }
  return found[0];
}

export function evaluate(expr: Expr, context: Context): CellValue {
  switch (expr.kind) {
    case "num":
      return expr.value;
    case "str":
      return expr.value;
    case "bool":
      return expr.value;
    case "null":
      return null;
    case "col":
      return lookup(context.scope, expr.table, expr.name);
    case "star":
      throw new SqlRuntimeError("* здесь нельзя — укажите колонку");
    case "unary": {
      const value = evaluate(expr.arg, context);
      if (expr.op === "not") return value === null ? null : !truthy(value);
      return value === null ? null : -Number(value);
    }
    case "binary":
      return binary(expr.op, expr.left, expr.right, context);
    case "call":
      return call(expr, context);
    case "case": {
      for (const branch of expr.whens) {
        if (truthy(evaluate(branch.when, context) ?? false)) return evaluate(branch.then, context);
      }
      return expr.fallback ? evaluate(expr.fallback, context) : null;
    }
    case "in": {
      const value = evaluate(expr.arg, context);
      const candidates = expr.query
        ? runSelect(expr.query, context.db).rows.map((row) => row[0])
        : expr.list.map((item) => evaluate(item, context));
      const found = candidates.some((candidate) => equals(value, candidate));
      return expr.negated ? !found : found;
    }
    case "between": {
      const value = evaluate(expr.arg, context);
      if (value === null) return null;
      const inside =
        compare(value, evaluate(expr.low, context)) >= 0 &&
        compare(value, evaluate(expr.high, context)) <= 0;
      return expr.negated ? !inside : inside;
    }
    case "isnull": {
      const value = evaluate(expr.arg, context);
      return expr.negated ? value !== null : value === null;
    }
    case "like": {
      const value = evaluate(expr.arg, context);
      const pattern = evaluate(expr.pattern, context);
      if (value === null || pattern === null) return null;
      const matched = likeToRegExp(String(pattern), expr.insensitive).test(String(value));
      return expr.negated ? !matched : matched;
    }
    case "subquery": {
      const result = runSelect(expr.query, context.db);
      return result.rows.length === 0 ? null : result.rows[0][0];
    }
    case "exists": {
      const result = runSelect(expr.query, context.db);
      return expr.negated ? result.rows.length === 0 : result.rows.length > 0;
    }
    default:
      throw new SqlRuntimeError("непонятное выражение");
  }
}

function binary(op: string, leftExpr: Expr, rightExpr: Expr, context: Context): CellValue {
  // Логические операторы вычисляют правую часть только при нужде: так
  // `x IS NOT NULL AND x > 0` не спотыкается на пустых значениях.
  if (op === "and") {
    const left = evaluate(leftExpr, context);
    if (left !== null && !truthy(left)) return false;
    const right = evaluate(rightExpr, context);
    if (left === null || right === null) return right !== null && !truthy(right) ? false : null;
    return truthy(right);
  }
  if (op === "or") {
    const left = evaluate(leftExpr, context);
    if (left !== null && truthy(left)) return true;
    const right = evaluate(rightExpr, context);
    if (left === null || right === null) return right !== null && truthy(right) ? true : null;
    return truthy(right);
  }

  const left = evaluate(leftExpr, context);
  const right = evaluate(rightExpr, context);

  if (op === "||") {
    if (left === null || right === null) return null;
    return String(left) + String(right);
  }

  // NULL заражает арифметику и сравнения — как в SQL.
  if (left === null || right === null) return null;

  switch (op) {
    case "+":
      return Number(left) + Number(right);
    case "-":
      return Number(left) - Number(right);
    case "*":
      return Number(left) * Number(right);
    case "/": {
      const divisor = Number(right);
      if (divisor === 0) throw new SqlRuntimeError("деление на ноль");
      // Целочисленное деление у целых операндов — как в PostgreSQL.
      const value = Number(left) / divisor;
      return Number.isInteger(Number(left)) && Number.isInteger(divisor) ? Math.trunc(value) : value;
    }
    case "%":
      return Number(left) % Number(right);
    case "=":
      return equals(left, right);
    case "<>":
      return !equals(left, right);
    case "<":
      return compare(left, right) < 0;
    case "<=":
      return compare(left, right) <= 0;
    case ">":
      return compare(left, right) > 0;
    case ">=":
      return compare(left, right) >= 0;
    default:
      throw new SqlRuntimeError(`оператор ${op} не поддержан`);
  }
}

function call(expr: Extract<Expr, { kind: "call" }>, context: Context): CellValue {
  const name = expr.name.toUpperCase();

  if (!AGGREGATES.has(name)) {
    return scalarFunction(
      name,
      expr.args.map((arg) => evaluate(arg, context)),
    );
  }

  const rows = context.group;
  if (!rows) throw new SqlRuntimeError(`${name}() требует группировки`);

  const argument = expr.args[0];
  const isStar = argument === undefined || argument.kind === "star";
  const values = rows.map((scope) =>
    isStar ? 1 : evaluate(argument, { ...context, scope, group: null }),
  );
  return aggregate(name, values, expr.distinct, isStar);
}

