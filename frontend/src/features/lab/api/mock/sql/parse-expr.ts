/** Выражения учебного SQL: логика, сравнения, арифметика, вызовы, CASE и приведение типа; подзапросы разбирает наследник. */

import type { BinaryOp, Expr, SelectStmt } from "./ast";
import { SqlCursor } from "./cursor";

export abstract class SqlExprParser extends SqlCursor {
  abstract parseSelect(): SelectStmt;

  parseExpr(): Expr {
    return this.parseOr();
  }
  protected parseOr(): Expr {
    let left = this.parseAnd();
    while (this.eat("OR")) left = { kind: "binary", op: "or", left, right: this.parseAnd() };
    return left;
  }
  protected parseAnd(): Expr {
    let left = this.parseNot();
    while (this.eat("AND")) left = { kind: "binary", op: "and", left, right: this.parseNot() };
    return left;
  }
  protected parseNot(): Expr {
    if (this.eat("NOT")) return { kind: "unary", op: "not", arg: this.parseNot() };
    return this.parseComparison();
  }
  protected parseComparison(): Expr {
    let left = this.parseAdditive();

    for (;;) {
      if (this.atPunct("=", "<>", "!=", "<", "<=", ">", ">=")) {
        const raw = this.next().text;
        const op = (raw === "!=" ? "<>" : raw) as BinaryOp;
        left = { kind: "binary", op, left, right: this.parseAdditive() };
        continue;
      }

      const negated = this.eat("NOT");

      if (this.eat("IN")) {
        this.expectPunct("(");
        if (this.at("SELECT") || this.at("WITH")) {
          const query = this.parseSelect();
          this.expectPunct(")");
          left = { kind: "in", arg: left, list: [], query, negated };
        } else {
          const list: Expr[] = [];
          do {
            list.push(this.parseExpr());
          } while (this.eatPunct(","));
          this.expectPunct(")");
          left = { kind: "in", arg: left, list, query: null, negated };
        }
        continue;
      }

      if (this.eat("BETWEEN")) {
        const low = this.parseAdditive();
        this.expectWord("AND");
        left = { kind: "between", arg: left, low, high: this.parseAdditive(), negated };
        continue;
      }

      if (this.at("LIKE", "ILIKE")) {
        const insensitive = this.next().upper === "ILIKE";
        left = { kind: "like", arg: left, pattern: this.parseAdditive(), negated, insensitive };
        continue;
      }

      if (this.eat("IS")) {
        const isNot = this.eat("NOT");
        this.expectWord("NULL");
        left = { kind: "isnull", arg: left, negated: isNot };
        continue;
      }

      if (negated) this.fail("после NOT ожидалось IN, LIKE или BETWEEN");
      return left;
    }
  }
  protected parseAdditive(): Expr {
    let left = this.parseMultiplicative();
    while (this.atPunct("+", "-", "||")) {
      const op = this.next().text as BinaryOp;
      left = { kind: "binary", op, left, right: this.parseMultiplicative() };
    }
    return left;
  }
  protected parseMultiplicative(): Expr {
    let left = this.parseUnary();
    while (this.atPunct("*", "/", "%")) {
      const op = this.next().text as BinaryOp;
      left = { kind: "binary", op, left, right: this.parseUnary() };
    }
    return left;
  }
  protected parseUnary(): Expr {
    if (this.eatPunct("-")) return { kind: "unary", op: "-", arg: this.parseUnary() };
    this.eatPunct("+");
    return this.parsePrimary();
  }
  protected parsePrimary(): Expr {
    const token = this.current;

    if (token.kind === "number") {
      this.next();
      return { kind: "num", value: Number(token.text) };
    }
    if (token.kind === "string") {
      this.next();
      return { kind: "str", value: token.text };
    }
    if (this.atPunct("*")) {
      this.next();
      return { kind: "star", table: null };
    }
    if (this.eatPunct("(")) {
      if (this.at("SELECT") || this.at("WITH")) {
        const query = this.parseSelect();
        this.expectPunct(")");
        return this.withCast({ kind: "subquery", query });
      }
      const inner = this.parseExpr();
      this.expectPunct(")");
      return this.withCast(inner);
    }

    if (token.kind !== "word") this.fail("ожидалось выражение");

    if (this.eat("NULL")) return { kind: "null" };
    if (this.eat("TRUE")) return { kind: "bool", value: true };
    if (this.eat("FALSE")) return { kind: "bool", value: false };
    if (this.at("CASE")) return this.withCast(this.parseCase());
    if (this.at("EXISTS")) {
      this.next();
      this.expectPunct("(");
      const query = this.parseSelect();
      this.expectPunct(")");
      return { kind: "exists", query, negated: false };
    }

    const name = this.next().text;

    if (this.atPunct("(")) return this.withCast(this.parseCall(name));

    if (this.eatPunct(".")) {
      if (this.eatPunct("*")) return { kind: "star", table: name };
      return this.withCast({ kind: "col", table: name, name: this.identifier() });
    }

    return this.withCast({ kind: "col", table: null, name });
  }
  protected parseCall(name: string): Expr {
    this.expectPunct("(");
    const upper = name.toUpperCase();
    const distinct = this.eat("DISTINCT");

    // EXTRACT(YEAR FROM date) — синтаксис с ключевым словом внутри скобок.
    if (upper === "EXTRACT") {
      const field = this.identifier();
      this.expectWord("FROM");
      const arg = this.parseExpr();
      this.expectPunct(")");
      return { kind: "call", name: "EXTRACT", args: [{ kind: "str", value: field }, arg], distinct };
    }

    const args: Expr[] = [];
    if (!this.atPunct(")")) {
      do {
        args.push(this.parseExpr());
      } while (this.eatPunct(","));
    }
    this.expectPunct(")");
    return { kind: "call", name: upper, args, distinct };
  }
  protected parseCase(): Expr {
    this.expectWord("CASE");
    // Форма `CASE выражение WHEN значение` сводится к сравнению с ним.
    const subject = this.at("WHEN") ? null : this.parseExpr();
    const whens: { when: Expr; then: Expr }[] = [];
    while (this.eat("WHEN")) {
      const condition = this.parseExpr();
      this.expectWord("THEN");
      const value = this.parseExpr();
      whens.push({
        when: subject ? { kind: "binary", op: "=", left: subject, right: condition } : condition,
        then: value,
      });
    }
    const fallback = this.eat("ELSE") ? this.parseExpr() : null;
    this.expectWord("END");
    return { kind: "case", whens, fallback };
  }
  /** Приведение типа `::text` разбирается и отбрасывается: значения нетипизированы. */
  protected withCast(expr: Expr): Expr {
    while (this.eatPunct("::")) {
      this.identifier();
      // `numeric(10,2)` — параметры типа пропускаем.
      if (this.eatPunct("(")) {
        while (!this.eatPunct(")")) this.next();
      }
    }
    return expr;
  }
}
