/**
 * Парсер учебного Python.
 *
 * Разобрано то, из чего состоят задания первых курсов: присваивания, условия,
 * циклы, функции, списки, словари, срезы, генераторы списков и f-строки.
 * Классов, исключений и модулей нет — код, которому они нужны, дождётся
 * настоящей песочницы, а не мока.
 */

import type { PyExpr, PyStatement } from "./ast";
import { PySyntaxError, tokenizePython, type PyToken } from "./lexer";
import { PyExprParser } from "./parse-expr";

class PyParser extends PyExprParser {
  parseModule(): PyStatement[] {
    const body: PyStatement[] = [];
    while (!this.at("eof")) {
      if (this.eat("newline")) continue;
      body.push(this.parseStatement());
    }
    return body;
  }
  protected parseBlock(): PyStatement[] {
    this.expect("op", ":");
    // Однострочное тело: `if x: print(1)`.
    if (!this.at("newline")) return [this.parseSimple()];

    this.expect("newline");
    this.expect("indent");
    const body: PyStatement[] = [];
    while (!this.at("dedent") && !this.at("eof")) {
      if (this.eat("newline")) continue;
      body.push(this.parseStatement());
    }
    this.eat("dedent");
    if (body.length === 0) throw new PySyntaxError("пустой блок после «:»", this.current.line);
    return body;
  }
  protected parseStatement(): PyStatement {
    const { line } = this.current;

    if (this.at("name", "if")) {
      this.position += 1;
      const branches = [{ when: this.parseExpr(), body: this.parseBlock() }];
      let fallback: PyStatement[] = [];
      for (;;) {
        while (this.at("newline")) this.position += 1;
        if (this.eat("name", "elif")) {
          branches.push({ when: this.parseExpr(), body: this.parseBlock() });
          continue;
        }
        if (this.eat("name", "else")) fallback = this.parseBlock();
        break;
      }
      return { kind: "if", branches, fallback, line };
    }

    if (this.eat("name", "for")) {
      const target = this.parseTarget();
      this.expect("name", "in");
      const source = this.parseExpr();
      return { kind: "for", target, source, body: this.parseBlock(), line };
    }

    if (this.eat("name", "while")) {
      const when = this.parseExpr();
      return { kind: "while", when, body: this.parseBlock(), line };
    }

    if (this.eat("name", "def")) {
      const name = this.expect("name").text;
      this.expect("op", "(");
      const params: { name: string; fallback: PyExpr | null }[] = [];
      while (!this.at("op", ")")) {
        const parameter = this.expect("name").text;
        params.push({ name: parameter, fallback: this.eat("op", "=") ? this.parseExpr() : null });
        if (!this.eat("op", ",")) break;
      }
      this.expect("op", ")");
      // Аннотация возвращаемого типа разбирается и отбрасывается.
      if (this.eat("op", "->")) this.parseExpr();
      return { kind: "def", name, params, body: this.parseBlock(), line };
    }

    const simple = this.parseSimple();
    if (!this.at("eof") && !this.at("dedent")) this.expect("newline");
    return simple;
  }
  protected parseSimple(): PyStatement {
    const { line } = this.current;

    if (this.eat("name", "return")) {
      const value = this.at("newline") || this.at("eof") ? null : this.parseExpr();
      return { kind: "return", value, line };
    }
    if (this.eat("name", "break")) return { kind: "break", line };
    if (this.eat("name", "continue")) return { kind: "continue", line };
    if (this.eat("name", "pass")) return { kind: "pass", line };

    if (this.at("name", "import") || this.at("name", "from")) {
      const parts: string[] = [];
      while (!this.at("newline") && !this.at("eof")) parts.push(this.tokens[this.position++].text);
      return { kind: "import", module: parts.join(" "), line };
    }

    const expr = this.parseExpr();

    const assignment = ["=", "+=", "-=", "*=", "/=", "//=", "%=", "**="].find((op) =>
      this.at("op", op),
    );
    if (assignment) {
      this.position += 1;
      const value = this.parseExpr();
      return {
        kind: "assign",
        target: this.toTarget(expr, line),
        value,
        op: assignment === "=" ? null : assignment.slice(0, -1),
        line,
      };
    }

    return { kind: "expr", expr, line };
  }
  /**
   * Разбирает f-строку: текст между `{}` — обычные куски, внутри — выражения.
   *
   * Выражение разбирается тем же парсером на отдельных токенах: писать для
   * него второй разбор пришлось бы ровно такой же.
   */
  protected parseFString(token: PyToken): PyExpr {
    const parts: Extract<PyExpr, { kind: "fstr" }>["parts"] = [];
    let text = "";
    let i = 0;

    while (i < token.text.length) {
      const ch = token.text[i];
      if (ch === "{" && token.text[i + 1] === "{") {
        text += "{";
        i += 2;
        continue;
      }
      if (ch === "}" && token.text[i + 1] === "}") {
        text += "}";
        i += 2;
        continue;
      }
      if (ch !== "{") {
        text += ch;
        i += 1;
        continue;
      }

      const end = token.text.indexOf("}", i);
      if (end < 0) throw new PySyntaxError("в f-строке не закрыта «{»", token.line);
      if (text !== "") {
        parts.push({ text });
        text = "";
      }
      const body = token.text.slice(i + 1, end);
      const [source, spec = null] = body.split(":");
      const inner = new PyParser(tokenizePython(source.trim()));
      parts.push({ expr: inner.parseExpr(), spec });
      i = end + 1;
    }

    if (text !== "") parts.push({ text });
    return { kind: "fstr", parts };
  }
}

export function parsePython(source: string): PyStatement[] {
  return new PyParser(tokenizePython(source)).parseModule();
}
