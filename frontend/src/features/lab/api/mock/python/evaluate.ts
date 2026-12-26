/** Вычисление выражений учебного Python, поиск имён и присваивание; вызов функций исполняет наследник. */

import { typeName } from "./values";
import type { PyExpr, PyTarget } from "./ast";
import type { Frame } from "./control";
import { PyMethods } from "./methods";
import {
  dictKey,
  isObject,
  iterate,
  list,
  pyRepr,
  PyRuntimeError,
  type PyValue,
  truthy,
} from "./values";

export abstract class PyEvaluator extends PyMethods {
  protected abstract call(expr: Extract<PyExpr, { kind: "call" }>, frame: Frame): PyValue;

  protected eval(expr: PyExpr, frame: Frame): PyValue {
    switch (expr.kind) {
      case "num":
        return expr.value;
      case "str":
        return expr.value;
      case "bool":
        return expr.value;
      case "none":
        return null;
      case "name":
        return this.lookup(expr.name, frame, null);
      case "list":
        return list(expr.items.map((item) => this.eval(item, frame)));
      case "tuple":
        return { k: "tuple", items: expr.items.map((item) => this.eval(item, frame)) };
      case "dict": {
        const entries = new Map<string, { key: PyValue; value: PyValue }>();
        for (const entry of expr.entries) {
          const key = this.eval(entry.key, frame);
          entries.set(dictKey(key), { key, value: this.eval(entry.value, frame) });
        }
        return { k: "dict", entries };
      }
      case "fstr":
        return expr.parts
          .map((part) =>
            "text" in part ? part.text : this.format(this.eval(part.expr, frame), part.spec),
          )
          .join("");
      case "unary": {
        const value = this.eval(expr.arg, frame);
        if (expr.op === "not") return !truthy(value);
        if (typeof value !== "number") {
          throw new PyRuntimeError("TypeError", `унарный ${expr.op} не работает с ${typeName(value)}`);
        }
        return expr.op === "-" ? -value : value;
      }
      case "binary":
        return this.binary(expr.op, this.eval(expr.left, frame), this.eval(expr.right, frame), null);
      case "compare":
        return this.compare(expr.op, this.eval(expr.left, frame), this.eval(expr.right, frame));
      case "bool_op": {
        const left = this.eval(expr.left, frame);
        if (expr.op === "and") return truthy(left) ? this.eval(expr.right, frame) : left;
        return truthy(left) ? left : this.eval(expr.right, frame);
      }
      case "ternary":
        return truthy(this.eval(expr.when, frame))
          ? this.eval(expr.then, frame)
          : this.eval(expr.fallback, frame);
      case "index": {
        const container = this.eval(expr.target, frame);
        const index = this.eval(expr.index, frame);
        if (typeof container === "string") return container[this.listIndex(container, index, null)];
        if (isObject(container) && (container.k === "list" || container.k === "tuple")) {
          return container.items[this.listIndex(container, index, null)];
        }
        if (isObject(container) && container.k === "dict") {
          const entry = container.entries.get(dictKey(index));
          if (!entry) throw new PyRuntimeError("KeyError", pyRepr(index));
          return entry.value;
        }
        throw new PyRuntimeError("TypeError", `${typeName(container)} не поддерживает индексы`);
      }
      case "slice": {
        const container = this.eval(expr.target, frame);
        const from = expr.from === null ? undefined : Number(this.eval(expr.from, frame));
        const to = expr.to === null ? undefined : Number(this.eval(expr.to, frame));
        if (typeof container === "string") return container.slice(from, to);
        if (isObject(container) && (container.k === "list" || container.k === "tuple")) {
          const items = container.items.slice(from, to);
          return container.k === "list" ? list(items) : { k: "tuple", items };
        }
        throw new PyRuntimeError("TypeError", `${typeName(container)} не поддерживает срезы`);
      }
      case "comprehension": {
        const result: PyValue[] = [];
        const scope: Frame = new Map(frame);
        for (const item of iterate(this.eval(expr.source, frame))) {
          this.tick(null);
          this.assign(expr.target, item, scope, 0);
          if (expr.when && !truthy(this.eval(expr.when, scope))) continue;
          result.push(this.eval(expr.item, scope));
        }
        return list(result);
      }
      case "attribute":
        return this.method(this.eval(expr.target, frame), expr.name);
      case "call":
        return this.call(expr, frame);
      default:
        throw new PyRuntimeError("TypeError", "непонятное выражение");
    }
  }
  protected lookup(name: string, frame: Frame, line: number | null): PyValue {
    if (frame.has(name)) return frame.get(name)!;
    if (this.globals.has(name)) return this.globals.get(name)!;
    const builtin = this.builtin(name);
    if (builtin) return builtin;
    throw new PyRuntimeError("NameError", `имя «${name}» не определено`, line);
  }
  protected evalTarget(target: PyTarget, frame: Frame, line: number): PyValue {
    if (target.kind === "name") return this.lookup(target.name, frame, line);
    if (target.kind === "index") {
      return this.eval({ kind: "index", target: target.target, index: target.index }, frame);
    }
    throw new PyRuntimeError("TypeError", "такое присваивание не поддержано", line);
  }
  protected assign(target: PyTarget, value: PyValue, frame: Frame, line: number): void {
    switch (target.kind) {
      case "name":
        frame.set(target.name, value);
        return;
      case "index": {
        const container = this.eval(target.target, frame);
        const index = this.eval(target.index, frame);
        if (isObject(container) && container.k === "list") {
          const position = this.listIndex(container, index, line);
          container.items[position] = value;
          return;
        }
        if (isObject(container) && container.k === "dict") {
          container.entries.set(dictKey(index), { key: index, value });
          return;
        }
        throw new PyRuntimeError("TypeError", `${typeName(container)} не поддерживает присваивание по ключу`, line);
      }
      case "tuple": {
        const items = iterate(value);
        if (items.length !== target.items.length) {
          throw new PyRuntimeError(
            "ValueError",
            `нужно ${target.items.length} значений, а получено ${items.length}`,
            line,
          );
        }
        target.items.forEach((item, index) => this.assign(item, items[index], frame, line));
        return;
      }
      default:
        throw new PyRuntimeError("TypeError", "такое присваивание не поддержано", line);
    }
  }
}
