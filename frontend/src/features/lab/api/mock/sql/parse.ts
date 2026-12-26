/**
 * Парсер учебного подмножества SQL.
 *
 * Поддержаны конструкции, на которых учат запросам: SELECT с выражениями и
 * псевдонимами, JOIN, WHERE, GROUP BY / HAVING, ORDER BY, LIMIT / OFFSET,
 * CTE, подзапросы в FROM и в IN, CASE и обычный набор функций. Оконных
 * функций и DML нет намеренно: их появление — повод подключить настоящий
 * PostgreSQL, а не наращивать мок.
 */

import type { Expr, Join, SelectStmt, Source } from "./ast";
import { SqlExprParser } from "./parse-expr";
import { SqlSyntaxError, tokenize } from "./tokenize";

/** Слова, на которых заканчивается список выражений или список источников. */
const STOP_WORDS = new Set([
  "FROM",
  "WHERE",
  "GROUP",
  "HAVING",
  "ORDER",
  "LIMIT",
  "OFFSET",
  "JOIN",
  "INNER",
  "LEFT",
  "RIGHT",
  "FULL",
  "CROSS",
  "ON",
  "AND",
  "OR",
  "UNION",
  "AS",
  "WITH",
]);

class Parser extends SqlExprParser {
  parseStatement(): SelectStmt {
    const statement = this.parseSelect();
    this.eatPunct(";");
    if (this.current.kind !== "eof") this.fail("лишнее после конца запроса");
    return statement;
  }
  parseSelect(): SelectStmt {
    const ctes: { name: string; query: SelectStmt }[] = [];
    if (this.eat("WITH")) {
      do {
        const name = this.identifier();
        this.expectWord("AS");
        this.expectPunct("(");
        ctes.push({ name, query: this.parseSelect() });
        this.expectPunct(")");
      } while (this.eatPunct(","));
    }

    this.expectWord("SELECT");
    const distinct = this.eat("DISTINCT");
    if (this.at("ALL")) this.eat("ALL");

    const columns: SelectStmt["columns"] = [];
    do {
      const expr = this.parseExpr();
      columns.push({ expr, alias: this.parseAlias() });
    } while (this.eatPunct(","));

    let from: Source | null = null;
    const joins: Join[] = [];
    if (this.eat("FROM")) {
      from = this.parseSource();
      // Через запятую в FROM — декартово произведение, старая форма JOIN.
      while (this.eatPunct(",")) {
        joins.push({ type: "cross", source: this.parseSource(), on: null });
      }
      for (;;) {
        const join = this.parseJoin();
        if (!join) break;
        joins.push(join);
      }
    }

    const where = this.eat("WHERE") ? this.parseExpr() : null;

    const groupBy: Expr[] = [];
    if (this.eat("GROUP")) {
      this.expectWord("BY");
      do {
        groupBy.push(this.parseExpr());
      } while (this.eatPunct(","));
    }

    const having = this.eat("HAVING") ? this.parseExpr() : null;

    const orderBy: SelectStmt["orderBy"] = [];
    if (this.eat("ORDER")) {
      this.expectWord("BY");
      do {
        const expr = this.parseExpr();
        const descending = this.eat("DESC");
        if (!descending) this.eat("ASC");
        // По умолчанию NULL идут последними при ASC и первыми при DESC —
        // так их сортирует PostgreSQL, и учебный вывод должен совпадать.
        let nullsLast = !descending;
        if (this.eat("NULLS")) {
          nullsLast = !this.eat("FIRST");
          if (nullsLast) this.eat("LAST");
        }
        orderBy.push({ expr, direction: descending ? "desc" : "asc", nullsLast });
      } while (this.eatPunct(","));
    }

    let limit: number | null = null;
    let offset: number | null = null;
    for (;;) {
      if (this.eat("LIMIT")) {
        limit = this.eat("ALL") ? null : Number(this.next().text);
        continue;
      }
      if (this.eat("OFFSET")) {
        offset = Number(this.next().text);
        this.eat("ROWS", "ROW");
        continue;
      }
      break;
    }

    return {
      with: ctes,
      distinct,
      columns,
      from,
      joins,
      where,
      groupBy,
      having,
      orderBy,
      limit,
      offset,
    };
  }
  /** Псевдоним после выражения или источника: `AS name` либо просто `name`. */
  protected parseAlias(): string | null {
    if (this.eat("AS")) return this.identifier();
    if (this.current.kind === "word" && !STOP_WORDS.has(this.current.upper)) {
      return this.next().text;
    }
    return null;
  }
  protected parseSource(): Source {
    if (this.eatPunct("(")) {
      const query = this.parseSelect();
      this.expectPunct(")");
      const alias = this.parseAlias();
      if (!alias) this.fail("подзапросу в FROM нужен псевдоним");
      return { kind: "subquery", query, alias };
    }
    let name = this.identifier();
    // Схема перед таблицей: `public.film`. Учебная база одна, схему опускаем.
    if (this.atPunct(".")) {
      this.next();
      name = this.identifier();
    }
    return { kind: "table", name, alias: this.parseAlias() };
  }
  protected parseJoin(): Join | null {
    const start = this.position;
    let type: Join["type"] = "inner";

    if (this.eat("CROSS")) type = "cross";
    else if (this.eat("LEFT")) type = "left";
    else if (this.eat("RIGHT")) type = "right";
    else if (this.eat("FULL")) type = "left";
    else if (this.eat("INNER")) type = "inner";

    this.eat("OUTER");

    if (!this.eat("JOIN")) {
      this.position = start;
      return null;
    }

    const source = this.parseSource();
    const on = this.eat("ON") ? this.parseExpr() : null;
    if (!on && type !== "cross") {
      // USING в учебных запросах встречается редко, а молча склеенные таблицы
      // дают неверный ответ, который сложно объяснить. Лучше сказать сразу.
      this.fail("после JOIN нужно условие ON");
    }
    return { type, source, on };
  }

  // Разбор по уровням приоритета: OR → AND → NOT → сравнения → сложение →
  // умножение → унарный минус → первичное выражение.
}

export function parseSql(sql: string): SelectStmt {
  const trimmed = sql.trim();
  if (trimmed === "") throw new SqlSyntaxError("пустой запрос", 0);
  return new Parser(tokenize(trimmed)).parseStatement();
}
