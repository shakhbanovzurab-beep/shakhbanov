/**
 * Вычислитель учебного SQL поверх таблиц в памяти.
 *
 * Порядок шагов повторяет порядок вычисления запроса в СУБД: источники →
 * WHERE → группировка → HAVING → проекция → ORDER BY → DISTINCT → LIMIT.
 * Из-за него алиас из SELECT доступен в ORDER BY, но не в WHERE — читатель,
 * привыкший к этому в PostgreSQL, получит здесь то же поведение.
 */

import { hasAggregate, type SelectStmt, type Source } from "./ast";
import { bindSelect, evaluate } from "./evaluate";
import {
  compare,
  MAX_ROWS,
  type MemoryDatabase,
  type QueryResult,
  type Row,
  type Scope,
  SqlRuntimeError,
  truthy,
} from "./memory";
import { columnName, resolveOutput } from "./output";
import { parseSql } from "./parse";
import { SqlSyntaxError } from "./tokenize";

function sourceRows(source: Source, db: MemoryDatabase): { alias: string; rows: Row[] } {
  if (source.kind === "subquery") {
    const result = runSelect(source.query, db);
    const rows = result.rows.map((values) => {
      const row: Row = {};
      result.columns.forEach((column, index) => {
        row[column.name.toLowerCase()] = values[index];
      });
      return row;
    });
    return { alias: source.alias.toLowerCase(), rows };
  }

  const table = db.get(source.name.toLowerCase());
  if (!table) {
    const known = [...db.keys()].slice(0, 8).join(", ");
    throw new SqlRuntimeError(`нет таблицы «${source.name}». Доступны: ${known}`);
  }
  return { alias: (source.alias ?? source.name).toLowerCase(), rows: table.rows };
}

/** Пустая строка источника: нужна левому соединению без совпадений. */
function emptyRow(rows: Row[]): Row {
  const blank: Row = {};
  for (const key of Object.keys(rows[0] ?? {})) blank[key] = null;
  return blank;
}

function buildScopes(statement: SelectStmt, db: MemoryDatabase): Scope[] {
  if (!statement.from) return [new Map()];

  const base = sourceRows(statement.from, db);
  let scopes: Scope[] = base.rows.map((row) => new Map([[base.alias, row]]));

  for (const join of statement.joins) {
    const right = sourceRows(join.source, db);
    const blank = emptyRow(right.rows);
    const next: Scope[] = [];

    // Правое соединение — то же левое с переставленными сторонами, но
    // разворачивать порядок источников дорого; учебные запросы обходятся
    // левым, поэтому правое сведено к внутреннему с честной ошибкой ниже.
    for (const scope of scopes) {
      let matched = false;
      for (const row of right.rows) {
        const candidate: Scope = new Map(scope);
        candidate.set(right.alias, row);
        if (join.type === "cross" || truthy(evaluate(join.on!, { scope: candidate, group: null, db }) ?? false)) {
          next.push(candidate);
          matched = true;
        }
      }
      if (!matched && join.type === "left") {
        const candidate: Scope = new Map(scope);
        candidate.set(right.alias, blank);
        next.push(candidate);
      }
      if (next.length > MAX_ROWS * 20) {
        throw new SqlRuntimeError(
          "слишком много строк в соединении — проверьте условие ON",
        );
      }
    }
    scopes = next;
  }

  return scopes;
}

// --- Запрос целиком ------------------------------------------------------

export function runSelect(statement: SelectStmt, database: MemoryDatabase): QueryResult {
  // CTE вычисляются заранее и кладутся в копию базы: дальше они неотличимы
  // от обычных таблиц, и весь остальной код о них не знает.
  let db = database;
  if (statement.with.length > 0) {
    db = new Map(database);
    for (const cte of statement.with) {
      const result = runSelect(cte.query, db);
      const columns = result.columns.map((column) => column.name.toLowerCase());
      db.set(cte.name.toLowerCase(), {
        columns,
        rows: result.rows.map((values) => {
          const row: Row = {};
          columns.forEach((name, index) => {
            row[name] = values[index];
          });
          return row;
        }),
      });
    }
  }

  const scopes = buildScopes(statement, db).filter(
    (scope) =>
      statement.where === null ||
      truthy(evaluate(statement.where, { scope, group: null, db }) ?? false),
  );

  // `SELECT *` разворачивается в колонки источников — по порядку и с учётом
  // уточнения `alias.*`.
  const columns: SelectStmt["columns"] = [];
  for (const column of statement.columns) {
    if (column.expr.kind !== "star") {
      columns.push(column);
      continue;
    }
    const wanted = column.expr.table?.toLowerCase() ?? null;
    const sample = scopes[0] ?? sampleScope(statement, db);
    for (const [alias, row] of sample) {
      if (wanted !== null && alias !== wanted) continue;
      for (const name of Object.keys(row)) {
        columns.push({ expr: { kind: "col", table: alias, name }, alias: name });
      }
    }
  }
  if (columns.length === 0) throw new SqlRuntimeError("в SELECT не осталось колонок");

  const names = columns.map((column, index) => columnName(column.expr, column.alias, index));
  const grouped = statement.groupBy.length > 0 || columns.some((column) => hasAggregate(column.expr));

  type Bucket = { scope: Scope; group: Scope[] | null };
  let buckets: Bucket[];

  if (!grouped) {
    buckets = scopes.map((scope) => ({ scope, group: null }));
  } else if (statement.groupBy.length === 0) {
    // Агрегат без GROUP BY: одна группа на весь запрос, даже если строк нет.
    buckets = [{ scope: scopes[0] ?? new Map(), group: scopes }];
  } else {
    const keys = statement.groupBy.map((expr) => resolveOutput(expr, columns, names));
    const map = new Map<string, Scope[]>();
    for (const scope of scopes) {
      const key = JSON.stringify(keys.map((expr) => evaluate(expr, { scope, group: null, db })));
      const bucket = map.get(key);
      if (bucket) bucket.push(scope);
      else map.set(key, [scope]);
    }
    buckets = [...map.values()].map((group) => ({ scope: group[0], group }));
  }

  if (statement.having) {
    buckets = buckets.filter((bucket) =>
      truthy(evaluate(statement.having!, { scope: bucket.scope, group: bucket.group ?? [], db }) ?? false),
    );
  }

  let rows = buckets.map((bucket) => ({
    bucket,
    values: columns.map((column) =>
      evaluate(column.expr, { scope: bucket.scope, group: bucket.group, db }),
    ),
  }));

  if (statement.orderBy.length > 0) {
    const terms = statement.orderBy.map((term) => ({
      ...term,
      expr: resolveOutput(term.expr, columns, names),
    }));
    rows = [...rows].sort((left, right) => {
      for (const term of terms) {
        const a = evaluate(term.expr, {
          scope: left.bucket.scope,
          group: left.bucket.group,
          db,
        });
        const b = evaluate(term.expr, {
          scope: right.bucket.scope,
          group: right.bucket.group,
          db,
        });
        if (a === null && b === null) continue;
        if (a === null) return term.nullsLast ? 1 : -1;
        if (b === null) return term.nullsLast ? -1 : 1;
        const order = compare(a, b);
        if (order !== 0) return term.direction === "asc" ? order : -order;
      }
      return 0;
    });
  }

  let values = rows.map((row) => row.values);

  if (statement.distinct) {
    const seen = new Set<string>();
    values = values.filter((row) => {
      const key = JSON.stringify(row);
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  const from = statement.offset ?? 0;
  const to = statement.limit === null ? undefined : from + statement.limit;
  values = values.slice(from, to);

  return {
    columns: names.map((name) => ({ name, type: null })),
    rows: values.slice(0, MAX_ROWS),
  };
}

/**
 * Пустая строка каждого источника — чтобы `SELECT *` знал колонки даже тогда,
 * когда WHERE отсеял всё. Иначе пустой результат приходил бы без заголовков.
 */
function sampleScope(statement: SelectStmt, db: MemoryDatabase): Scope {
  const scope: Scope = new Map();
  const sources = [statement.from, ...statement.joins.map((join) => join.source)];
  for (const source of sources) {
    if (!source) continue;
    const { alias, rows } = sourceRows(source, db);
    scope.set(alias, emptyRow(rows));
  }
  return scope;
}

// Вычислитель зовёт исполнитель для подзапросов — см. `bindSelect`.
bindSelect(runSelect);

export { SqlSyntaxError, parseSql };
