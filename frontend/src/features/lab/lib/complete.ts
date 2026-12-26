/**
 * Автодополнение кода.
 *
 * Подсказка полезна ровно в той мере, в какой она знает контекст. Список всех
 * ключевых слов языка не помогает никому: читатель и так их помнит, а того,
 * чего он не помнит, — имён колонок учебной таблицы — в таком списке нет.
 *
 * Поэтому для SQL разбирается сам запрос. Из `FROM` и `JOIN` собираются
 * таблицы вместе с псевдонимами, и дальше в `SELECT`, `WHERE`, `ON` и
 * `GROUP BY` предлагаются колонки именно этих таблиц — как в DBeaver. После
 * точки предлагаются колонки одной таблицы: той, которой принадлежит
 * псевдоним слева.
 *
 * Для Python и PySpark контекст живёт в ядре: там известны и переменные
 * читателя, и то, что он только что импортировал. Здесь остаётся запасной
 * набор на случай, когда ядро ещё не поднято, — ключевые слова и объявленные
 * библиотеки.
 */

import type { DatasetSchema, LabLanguage } from "../types";

import { chromeText } from "./chrome-text";

/** Что предлагается и откуда оно взялось: вид рисуется значком в списке. */
export type SuggestionKind = "column" | "table" | "alias" | "keyword" | "name" | "module";

export type Suggestion = {
  label: string;
  kind: SuggestionKind;
  /** Подпись справа: тип колонки, таблица-владелец, вид имени. */
  detail?: string;
};

/** Что заменить и на что. Границы — в символах исходного текста. */
export type Completion = { from: number; to: number; items: Suggestion[] };

/** Сколько подсказок показывать. Длиннее список читать уже не глазами. */
const LIMIT = 12;

/** Символы, из которых состоит дополняемое слово. Точка входит: `f.title`. */
const WORD = /[A-Za-z_$][\w$]*$/;
const QUALIFIED = /([A-Za-z_$][\w$]*)\.([\w$]*)$/;

const SQL_KEYWORDS = [
  "SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "OFFSET",
  "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "FULL JOIN", "ON", "AS",
  "AND", "OR", "NOT", "IN", "IS NULL", "IS NOT NULL", "BETWEEN", "LIKE", "ILIKE",
  "COUNT", "SUM", "AVG", "MIN", "MAX", "ROUND", "COALESCE", "DISTINCT",
  "CASE", "WHEN", "THEN", "ELSE", "END", "WITH", "UNION", "ASC", "DESC",
  "EXTRACT", "DATE_TRUNC", "NOW", "CAST",
];

/** Ключевые слова, после которых читатель называет таблицу, а не колонку. */
const AFTER_TABLE = /\b(from|join|update|into)\s+[\w$]*$/i;

const PYTHON_KEYWORDS = [
  "and", "as", "assert", "async", "await", "break", "class", "continue", "def",
  "del", "elif", "else", "except", "False", "finally", "for", "from", "global",
  "if", "import", "in", "is", "lambda", "None", "nonlocal", "not", "or", "pass",
  "raise", "return", "True", "try", "while", "with", "yield",
];

const PYTHON_BUILTINS = [
  "abs", "all", "any", "bool", "dict", "dir", "enumerate", "filter", "float",
  "format", "getattr", "hasattr", "int", "isinstance", "len", "list", "map",
  "max", "min", "open", "print", "range", "repr", "reversed", "round", "set",
  "sorted", "str", "sum", "tuple", "type", "zip",
];

/** Объявленный набор учебного ядра. Тот же, что в `pyproject.toml`. */
const PYTHON_MODULES = ["numpy", "pandas", "matplotlib", "matplotlib.pyplot"];

const PYSPARK_HINTS = [
  "spark", "spark.read", "spark.sql", "createDataFrame", "select", "filter",
  "where", "groupBy", "agg", "orderBy", "withColumn", "join", "show",
  "printSchema", "count", "distinct", "limit", "col", "lit", "when",
];

/** Таблица, попавшая в запрос, и имя, под которым к ней обращаются. */
type Scoped = { table: string; alias: string };

/**
 * Таблицы запроса вместе с псевдонимами.
 *
 * Разбирается не весь SQL, а только то, что нужно подсказке: `FROM film f`,
 * `JOIN actor AS a`, перечисление через запятую. Полноценный разборщик здесь
 * был бы дороже пользы — подсказка вправе ошибиться и предложить лишнее, но
 * не вправе тормозить набор.
 */
export function tablesInScope(sql: string): Scoped[] {
  const found: Scoped[] = [];
  const clauses = /\b(?:from|join)\s+([\s\S]*?)(?=\b(?:where|group|order|having|limit|join|on|union|select)\b|$)/gi;

  for (const clause of sql.matchAll(clauses)) {
    for (const part of clause[1].split(",")) {
      const words = part.trim().split(/\s+/).filter(Boolean);
      if (words.length === 0) continue;
      const table = words[0].replace(/[^\w$.]/g, "");
      if (!table) continue;
      const next = words[1]?.toLowerCase() === "as" ? words[2] : words[1];
      const alias = (next ?? "").replace(/[^\w$]/g, "");
      found.push({ table, alias: alias || table });
    }
  }
  return found;
}

/** Отбирает подходящие по началу слова, не различая регистр. */
function matching(items: Suggestion[], prefix: string): Suggestion[] {
  if (prefix === "") return items.slice(0, LIMIT);
  const lower = prefix.toLowerCase();
  const starts = items.filter((item) => item.label.toLowerCase().startsWith(lower));
  // Совпадение с начала важнее совпадения внутри: читатель набирает начало.
  const inside = items.filter(
    (item) => !item.label.toLowerCase().startsWith(lower) && item.label.toLowerCase().includes(lower),
  );
  return [...starts, ...inside].slice(0, LIMIT);
}

function columnsOf(schema: DatasetSchema, table: string): Suggestion[] {
  const found = schema.tables.find((item) => item.name.toLowerCase() === table.toLowerCase());
  if (!found) return [];
  return found.columns.map((column) => ({
    label: column.name,
    kind: "column" as const,
    detail: `${column.type}${column.primary_key ? " · ключ" : ""}`,
  }));
}

/**
 * Подсказка для SQL.
 *
 * Возвращает `null`, когда предлагать нечего: пустой список хуже отсутствия
 * списка, потому что мешает набирать.
 */
export function completeSql(
  code: string,
  cursor: number,
  schema: DatasetSchema | null,
): Completion | null {
  const before = code.slice(0, cursor);

  // `f.tit` — колонки одной таблицы: той, чей это псевдоним.
  const qualified = QUALIFIED.exec(before);
  if (qualified && schema) {
    const [, owner, prefix] = qualified;
    const scoped = tablesInScope(code).find(
      (item) => item.alias.toLowerCase() === owner.toLowerCase(),
    );
    const table = scoped?.table ?? owner;
    const items = matching(columnsOf(schema, table), prefix);
    if (items.length === 0) return null;
    return { from: cursor - prefix.length, to: cursor, items };
  }

  const word = WORD.exec(before)?.[0] ?? "";
  const from = cursor - word.length;

  if (AFTER_TABLE.test(before)) {
    const tables: Suggestion[] = (schema?.tables ?? []).map((table) => ({
      label: table.name,
      kind: "table" as const,
      detail: `${table.columns.length} колонок`,
    }));
    const items = matching(tables, word);
    return items.length === 0 ? null : { from, to: cursor, items };
  }

  const scope = tablesInScope(code);
  const columns: Suggestion[] = [];
  const seen = new Set<string>();
  for (const { table, alias } of schema === null ? [] : scope) {
    for (const column of columnsOf(schema as DatasetSchema, table)) {
      if (seen.has(column.label)) continue;
      seen.add(column.label);
      // Подпись говорит, откуда колонка: в запросе с пятью соединениями это
      // единственный способ не перепутать `name` таблицы с `name` другой.
      columns.push({ ...column, detail: `${alias} · ${column.detail ?? ""}`.trim() });
    }
  }
  const aliases: Suggestion[] = scope.map(({ table, alias }) => ({
    label: alias,
    kind: "alias" as const,
    detail: table,
  }));
  const keywords: Suggestion[] = SQL_KEYWORDS.map((label) => ({ label, kind: "keyword" as const }));

  // Порядок намеренный: колонки таблиц запроса первыми. Их читатель и не
  // помнит, а ключевые слова знает наизусть.
  const items = matching([...columns, ...aliases, ...keywords], word);
  return items.length === 0 ? null : { from, to: cursor, items };
}

/**
 * Имена, объявленные в самом коде.
 *
 * Это то, ради чего подсказка в Python вообще нужна: ключевые слова читатель
 * помнит, а как он двадцатью строками выше назвал свой датафрейм — нет. Ядро
 * знает имена точнее, но отвечает по сети и только после запуска ячейки; здесь
 * они берутся из текста и доступны с первого символа.
 *
 * Разбора Python тут нет — только формы объявления, которые ни с чем не
 * спутать: `def`, `class`, `import`, присваивание в начале строки, переменная
 * цикла, `as`. Подсказка вправе не найти имя, спрятанное в хитрой
 * распаковке, но не вправе предложить то, чего читатель не писал.
 */
type Detail = "function" | "class" | "import" | "variable";

const DECLARATIONS: [RegExp, SuggestionKind, Detail][] = [
  [/\bdef\s+([A-Za-z_]\w*)/g, "name", "function"],
  [/\bclass\s+([A-Za-z_]\w*)/g, "name", "class"],
  [/\bimport\s+([A-Za-z_][\w.]*)/g, "module", "import"],
  [/\bas\s+([A-Za-z_]\w*)/g, "module", "import"],
  [/^[ \t]*([A-Za-z_]\w*)\s*(?:=[^=]|:\s*\w[^=]*=)/gm, "name", "variable"],
  [/\bfor\s+([A-Za-z_]\w*)\s*(?:,|\bin\b)/g, "name", "variable"],
];

export function localNames(code: string): Suggestion[] {
  const found = new Map<string, Suggestion>();
  const words = chromeText();
  for (const [pattern, kind, key] of DECLARATIONS) {
    const detail = words[key];
    for (const match of code.matchAll(pattern)) {
      const label = match[1];
      // Ключевое слово в позиции имени — след неполной строки вроде
      // `for in`: предлагать `in` как переменную было бы враньём.
      if (PYTHON_KEYWORDS.includes(label)) continue;
      if (!found.has(label)) found.set(label, { label, kind, detail });
    }
  }
  return [...found.values()];
}

/**
 * Подсказка для Python и PySpark.
 *
 * Имена читателя идут первыми, дальше встроенное и библиотеки. После точки
 * подсказки нет: что за объект слева — знает только запущенный интерпретатор,
 * а угадывать по имени переменной значит предлагать методы наугад.
 *
 * `scope` — код, который ядро уже выполнило: в ноутбуке это ячейки выше.
 * Переменная, объявленная в первой ячейке, должна подсказываться в пятой —
 * в ядре она жива, и разница между «объявлено здесь» и «объявлено выше»
 * читателя не касается.
 */
export function completeStatic(
  code: string,
  cursor: number,
  language: LabLanguage,
  scope = "",
): Completion | null {
  const before = code.slice(0, cursor);
  // После точки без ядра сказать нечего: что за объект слева — знает только
  // запущенный интерпретатор.
  if (QUALIFIED.test(before)) return null;

  const word = WORD.exec(before)?.[0] ?? "";
  if (word.length < 2) return null;

  const pool: Suggestion[] = [
    ...localNames(`${scope}\n${code}`),
    ...PYTHON_BUILTINS.map((label) => ({ label, kind: "name" as const, detail: chromeText().builtin })),
    ...PYTHON_MODULES.map((label) => ({ label, kind: "module" as const, detail: chromeText().library })),
    ...(language === "pyspark"
      ? PYSPARK_HINTS.map((label) => ({ label, kind: "name" as const, detail: "spark" }))
      : []),
    ...PYTHON_KEYWORDS.map((label) => ({ label, kind: "keyword" as const })),
  ];
  // Имя, которое читатель набирает прямо сейчас, само попало в объявления
  // на предыдущем символе: предлагать его как дополнение себя незачем.
  const items = matching(pool, word).filter((item) => item.label !== word);
  return items.length === 0 ? null : { from: cursor - word.length, to: cursor, items };
}
