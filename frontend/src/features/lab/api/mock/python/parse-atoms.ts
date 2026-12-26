import type { PyExpr, PyTarget } from "./ast";
import { PyCursor } from "./cursor";
import { isKeyword, PySyntaxError, type PyToken } from "./lexer";

/** Атомы и вызовы учебного Python и цели присваивания; выражения и f-строки разбирают наследники. */
export abstract class PyAtomParser extends PyCursor {
  abstract parseExpr(): PyExpr;
  protected abstract parseOr(): PyExpr;
  protected abstract parseTernary(): PyExpr;
  protected abstract parseFString(token: PyToken): PyExpr;

  /** Превращает уже разобранное выражение в цель присваивания. */
  protected toTarget(expr: PyExpr, line: number): PyTarget {
    if (expr.kind === "name") return { kind: "name", name: expr.name };
    if (expr.kind === "index") return { kind: "index", target: expr.target, index: expr.index };
    if (expr.kind === "attribute") return { kind: "attribute", target: expr.target, name: expr.name };
    if (expr.kind === "tuple" || expr.kind === "list") {
      return { kind: "tuple", items: expr.items.map((item) => this.toTarget(item, line)) };
    }
    throw new PySyntaxError("слева от «=» должно быть имя переменной", line);
  }
  protected parseTarget(): PyTarget {
    const first = this.parsePrimary();
    if (!this.at("op", ",")) return this.toTarget(first, this.current.line);
    const items: PyTarget[] = [this.toTarget(first, this.current.line)];
    while (this.eat("op", ",")) {
      if (this.at("name", "in")) break;
      items.push(this.toTarget(this.parsePrimary(), this.current.line));
    }
    return { kind: "tuple", items };
  }

  protected parsePrimary(): PyExpr {
    let value = this.parseAtom();

    for (;;) {
      if (this.eat("op", "(")) {
        const args: PyExpr[] = [];
        const kwargs: { name: string; value: PyExpr }[] = [];
        while (!this.at("op", ")")) {
          if (this.at("name") && this.tokens[this.position + 1]?.text === "=" &&
              this.tokens[this.position + 1]?.kind === "op") {
            const name = this.tokens[this.position].text;
            this.position += 2;
            kwargs.push({ name, value: this.parseTernary() });
          } else {
            args.push(this.parseTernary());
          }
          if (!this.eat("op", ",")) break;
        }
        this.expect("op", ")");
        value = { kind: "call", callee: value, args, kwargs };
        continue;
      }
      if (this.eat("op", ".")) {
        value = { kind: "attribute", target: value, name: this.expect("name").text };
        continue;
      }
      if (this.eat("op", "[")) {
        const from = this.at("op", ":") ? null : this.parseTernary();
        if (this.eat("op", ":")) {
          const to = this.at("op", "]") ? null : this.parseTernary();
          this.expect("op", "]");
          value = { kind: "slice", target: value, from, to };
        } else {
          this.expect("op", "]");
          value = { kind: "index", target: value, index: from! };
        }
        continue;
      }
      return value;
    }
  }
  protected parseAtom(): PyExpr {
    const token = this.current;

    if (token.kind === "number") {
      this.position += 1;
      return { kind: "num", value: Number(token.text) };
    }
    if (token.kind === "string") {
      this.position += 1;
      return { kind: "str", value: token.text };
    }
    if (token.kind === "fstring") {
      this.position += 1;
      return this.parseFString(token);
    }
    if (this.eat("name", "True")) return { kind: "bool", value: true };
    if (this.eat("name", "False")) return { kind: "bool", value: false };
    if (this.eat("name", "None")) return { kind: "none" };

    if (this.eat("op", "(")) {
      if (this.eat("op", ")")) return { kind: "tuple", items: [] };
      const inner = this.parseExpr();
      this.expect("op", ")");
      return inner;
    }

    if (this.eat("op", "[")) {
      if (this.eat("op", "]")) return { kind: "list", items: [] };
      const first = this.parseTernary();
      if (this.eat("name", "for")) {
        const target = this.parseTarget();
        this.expect("name", "in");
        // Источник и условие разбираются без тернарного оператора: иначе
        // `for w in words if len(w) > 4` читалось бы как `words if …`,
        // и фильтр генератора терялся. В грамматике Python здесь ровно
        // такое же ограничение.
        const source = this.parseOr();
        const when = this.eat("name", "if") ? this.parseOr() : null;
        this.expect("op", "]");
        return { kind: "comprehension", item: first, target, source, when };
      }
      const items = [first];
      while (this.eat("op", ",")) {
        if (this.at("op", "]")) break;
        items.push(this.parseTernary());
      }
      this.expect("op", "]");
      return { kind: "list", items };
    }

    if (this.eat("op", "{")) {
      const entries: { key: PyExpr; value: PyExpr }[] = [];
      while (!this.at("op", "}")) {
        const key = this.parseTernary();
        this.expect("op", ":");
        entries.push({ key, value: this.parseTernary() });
        if (!this.eat("op", ",")) break;
      }
      this.expect("op", "}");
      return { kind: "dict", entries };
    }

    if (token.kind === "name" && !isKeyword(token.text)) {
      this.position += 1;
      return { kind: "name", name: token.text };
    }

    throw new PySyntaxError(
      token.kind === "eof" ? "код обрывается на середине" : `здесь не может быть «${token.text}»`,
      token.line,
    );
  }
}
