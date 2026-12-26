import type { PyExpr } from "./ast";
import { PyAtomParser } from "./parse-atoms";

/** Выражения учебного Python: от кортежа без скобок до возведения в степень. */
export abstract class PyExprParser extends PyAtomParser {
  parseExpr(): PyExpr {
    const value = this.parseTernary();
    // Кортеж без скобок: `a, b = b, a` и `return 1, 2`.
    if (!this.at("op", ",")) return value;
    const items = [value];
    while (this.eat("op", ",")) {
      if (this.at("newline") || this.at("op", ")") || this.at("op", "]") || this.at("eof")) break;
      items.push(this.parseTernary());
    }
    return { kind: "tuple", items };
  }
  protected parseTernary(): PyExpr {
    const then = this.parseOr();
    if (!this.at("name", "if")) return then;
    this.position += 1;
    const when = this.parseOr();
    this.expect("name", "else");
    return { kind: "ternary", when, then, fallback: this.parseTernary() };
  }
  protected parseOr(): PyExpr {
    let left = this.parseAnd();
    while (this.eat("name", "or")) {
      left = { kind: "bool_op", op: "or", left, right: this.parseAnd() };
    }
    return left;
  }
  protected parseAnd(): PyExpr {
    let left = this.parseNot();
    while (this.eat("name", "and")) {
      left = { kind: "bool_op", op: "and", left, right: this.parseNot() };
    }
    return left;
  }
  protected parseNot(): PyExpr {
    if (this.eat("name", "not")) return { kind: "unary", op: "not", arg: this.parseNot() };
    return this.parseComparison();
  }
  protected parseComparison(): PyExpr {
    let left = this.parseAdditive();
    for (;;) {
      const operator = ["==", "!=", "<=", ">=", "<", ">"].find((candidate) =>
        this.at("op", candidate),
      );
      if (operator) {
        this.position += 1;
        left = { kind: "compare", op: operator, left, right: this.parseAdditive() };
        continue;
      }
      if (this.at("name", "in")) {
        this.position += 1;
        left = { kind: "compare", op: "in", left, right: this.parseAdditive() };
        continue;
      }
      if (this.at("name", "not") && this.tokens[this.position + 1]?.text === "in") {
        this.position += 2;
        left = { kind: "compare", op: "not in", left, right: this.parseAdditive() };
        continue;
      }
      if (this.at("name", "is")) {
        this.position += 1;
        const negated = this.eat("name", "not");
        left = { kind: "compare", op: negated ? "is not" : "is", left, right: this.parseAdditive() };
        continue;
      }
      return left;
    }
  }
  protected parseAdditive(): PyExpr {
    let left = this.parseMultiplicative();
    while (this.at("op", "+") || this.at("op", "-")) {
      const op = this.tokens[this.position++].text;
      left = { kind: "binary", op, left, right: this.parseMultiplicative() };
    }
    return left;
  }
  protected parseMultiplicative(): PyExpr {
    let left = this.parseUnary();
    while (["*", "/", "//", "%"].some((op) => this.at("op", op))) {
      const op = this.tokens[this.position++].text;
      left = { kind: "binary", op, left, right: this.parseUnary() };
    }
    return left;
  }
  protected parseUnary(): PyExpr {
    if (this.at("op", "-") || this.at("op", "+")) {
      const op = this.tokens[this.position++].text as "-" | "+";
      return { kind: "unary", op, arg: this.parseUnary() };
    }
    return this.parsePower();
  }
  protected parsePower(): PyExpr {
    const base = this.parsePrimary();
    // Возведение в степень правоассоциативно: 2 ** 3 ** 2 — это 2 ** 9.
    if (!this.eat("op", "**")) return base;
    return { kind: "binary", op: "**", left: base, right: this.parseUnary() };
  }
}
