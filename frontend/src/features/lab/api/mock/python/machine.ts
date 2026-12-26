/** Машина учебного Python: вывод, счётчик шагов, индексы, форматирование, арифметика и сравнения. */

import { typeName } from "./values";
import { type Frame, OUTPUT_LIMIT, STEP_LIMIT } from "./control";
import {
  dictKey,
  equal,
  isObject,
  iterate,
  list,
  order,
  type PyList,
  PyRuntimeError,
  pyStr,
  type PyTuple,
  type PyValue,
} from "./values";

export class PyMachine {
  protected output = "";
  protected steps = 0;
  /**
   * Глобальные переменные приходят снаружи и остаются жить после запуска:
   * ячейки ноутбука делят одно состояние, и переменная из первой обязана
   * быть видна во второй.
   */
  constructor(
    protected readonly stdin: string[],
    protected readonly globals: Frame = new Map(),
  ) {}
  protected write(text: string): void {
    if (this.output.length > OUTPUT_LIMIT * 40) {
      throw new PyRuntimeError("OutputError", "слишком много вывода — уберите печать из цикла");
    }
    this.output += text;
  }
  protected tick(line: number | null): void {
    this.steps += 1;
    if (this.steps > STEP_LIMIT) {
      throw new PyRuntimeError("TimeoutError", "код выполняется слишком долго", line);
    }
  }
  protected listIndex(container: PyList | PyTuple | string, index: PyValue, line: number | null): number {
    if (typeof index !== "number" || !Number.isInteger(index)) {
      throw new PyRuntimeError("TypeError", "индексом может быть только целое число", line);
    }
    const length = typeof container === "string" ? container.length : container.items.length;
    const position = index < 0 ? length + index : index;
    if (position < 0 || position >= length) {
      throw new PyRuntimeError("IndexError", "индекс за границами последовательности", line);
    }
    return position;
  }

  /** Спецификатор формата: поддержаны `.2f`, `d` и выравнивание по ширине. */
  protected format(value: PyValue, spec: string | null): string {
    if (!spec) return pyStr(value);
    const fixed = /^\.(\d+)f$/.exec(spec);
    if (fixed && typeof value === "number") return value.toFixed(Number(fixed[1]));
    const padded = /^(\d+)$/.exec(spec);
    if (padded) return pyStr(value).padStart(Number(padded[1]));
    return pyStr(value);
  }
  protected binary(op: string, left: PyValue, right: PyValue, line: number | null): PyValue {
    if (op === "+") {
      if (typeof left === "string" && typeof right === "string") return left + right;
      if (isObject(left) && isObject(right) && left.k === "list" && right.k === "list") {
        return list([...left.items, ...right.items]);
      }
    }
    if (op === "*") {
      // Повтор строки и списка: `"-" * 20` встречается в каждом втором уроке.
      if (typeof left === "string" && typeof right === "number") return left.repeat(right);
      if (typeof left === "number" && typeof right === "string") return right.repeat(left);
      if (isObject(left) && left.k === "list" && typeof right === "number") {
        return list(Array.from({ length: right }, () => left.items).flat());
      }
    }

    if (typeof left !== "number" || typeof right !== "number") {
      throw new PyRuntimeError(
        "TypeError",
        `оператор ${op} не работает с ${typeName(left)} и ${typeName(right)}`,
        line,
      );
    }

    switch (op) {
      case "+":
        return left + right;
      case "-":
        return left - right;
      case "*":
        return left * right;
      case "/":
        if (right === 0) throw new PyRuntimeError("ZeroDivisionError", "деление на ноль", line);
        return left / right;
      case "//":
        if (right === 0) throw new PyRuntimeError("ZeroDivisionError", "деление на ноль", line);
        return Math.floor(left / right);
      case "%":
        if (right === 0) throw new PyRuntimeError("ZeroDivisionError", "деление на ноль", line);
        // Питон берёт остаток со знаком делителя: -1 % 3 == 2.
        return ((left % right) + right) % right;
      case "**":
        return left ** right;
      default:
        throw new PyRuntimeError("TypeError", `оператор ${op} не поддержан`, line);
    }
  }
  protected compare(op: string, left: PyValue, right: PyValue): boolean {
    switch (op) {
      case "==":
        return equal(left, right);
      case "!=":
        return !equal(left, right);
      case "is":
        return left === right || (left === null && right === null);
      case "is not":
        return !(left === right || (left === null && right === null));
      case "in":
      case "not in": {
        const inside =
          typeof right === "string"
            ? right.includes(pyStr(left))
            : isObject(right) && right.k === "dict"
              ? right.entries.has(dictKey(left))
              : iterate(right).some((item) => equal(item, left));
        return op === "in" ? inside : !inside;
      }
      case "<":
        return order(left, right) < 0;
      case "<=":
        return order(left, right) <= 0;
      case ">":
        return order(left, right) > 0;
      case ">=":
        return order(left, right) >= 0;
      default:
        throw new PyRuntimeError("TypeError", `сравнение ${op} не поддержано`);
    }
  }
}
