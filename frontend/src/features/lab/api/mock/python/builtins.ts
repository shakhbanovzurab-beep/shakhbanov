/** Встроенные функции учебного Python и печать. */

import { pyRepr } from "./values";
import { STEP_LIMIT } from "./control";
import { PyMachine } from "./machine";
import {
  dictKey,
  isObject,
  iterate,
  list,
  order,
  type PyBuiltin,
  PyRuntimeError,
  pyStr,
  type PyValue,
  truthy,
  typeName,
} from "./values";

export class PyBuiltins extends PyMachine {
  protected print(args: PyValue[], kwargs: { name: string; value: PyValue }[]): PyValue {
    const separator = kwargs.find((kwarg) => kwarg.name === "sep");
    const end = kwargs.find((kwarg) => kwarg.name === "end");
    this.write(
      args.map(pyStr).join(separator ? pyStr(separator.value) : " ") +
        (end ? pyStr(end.value) : "\n"),
    );
    return null;
  }
  /** Встроенные функции. Список короткий и покрывает учебные задачи. */
  protected builtin(name: string): PyBuiltin | null {
    const make = (call: (args: PyValue[]) => PyValue): PyBuiltin => ({ k: "builtin", name, call });

    switch (name) {
      case "print":
        return make(() => null);
      case "len":
        return make((args) => {
          const value = args[0];
          if (typeof value === "string") return value.length;
          if (isObject(value) && value.k === "dict") return value.entries.size;
          return iterate(value).length;
        });
      case "range":
        return make((args) => {
          const numbers = args.map((arg) => Number(arg));
          const [from, to, step] =
            numbers.length === 1 ? [0, numbers[0], 1] : [numbers[0], numbers[1], numbers[2] ?? 1];
          if (step === 0) throw new PyRuntimeError("ValueError", "шаг range не может быть нулём");
          const items: PyValue[] = [];
          for (let value = from; step > 0 ? value < to : value > to; value += step) {
            if (items.length > STEP_LIMIT / 10) {
              throw new PyRuntimeError("ValueError", "слишком длинный range");
            }
            items.push(value);
          }
          return list(items);
        });
      case "sum":
        return make((args) => iterate(args[0]).reduce<number>((total, item) => total + Number(item), 0));
      case "min":
        return make((args) => {
          const items = args.length === 1 ? iterate(args[0]) : args;
          return items.reduce((a, b) => (order(a, b) <= 0 ? a : b));
        });
      case "max":
        return make((args) => {
          const items = args.length === 1 ? iterate(args[0]) : args;
          return items.reduce((a, b) => (order(a, b) >= 0 ? a : b));
        });
      case "sorted":
        return make((args) => list([...iterate(args[0])].sort(order)));
      case "reversed":
        return make((args) => list([...iterate(args[0])].reverse()));
      case "abs":
        return make((args) => Math.abs(Number(args[0])));
      case "round":
        return make((args) => {
          const digits = args.length > 1 ? Number(args[1]) : 0;
          const factor = 10 ** digits;
          return Math.round(Number(args[0]) * factor) / factor;
        });
      case "int":
        return make((args) => {
          const value = args[0];
          const parsed = typeof value === "string" ? Number(value.trim()) : Number(value);
          if (Number.isNaN(parsed)) {
            throw new PyRuntimeError("ValueError", `${pyRepr(value)} — не число`);
          }
          return Math.trunc(parsed);
        });
      case "float":
        return make((args) => Number(args[0]));
      case "str":
        return make((args) => pyStr(args[0]));
      case "bool":
        return make((args) => truthy(args[0]));
      case "list":
        return make((args) => list(args.length === 0 ? [] : [...iterate(args[0])]));
      case "set":
        return make((args) => {
          const seen = new Set<string>();
          const items = iterate(args[0]).filter((item) => {
            const key = dictKey(item);
            if (seen.has(key)) return false;
            seen.add(key);
            return true;
          });
          return list(items);
        });
      case "dict":
        return make(() => ({ k: "dict", entries: new Map() }));
      case "enumerate":
        return make((args) =>
          list(
            iterate(args[0]).map<PyValue>((item, index) => ({
              k: "tuple",
              items: [index, item],
            })),
          ),
        );
      case "zip":
        return make((args) => {
          const columns = args.map(iterate);
          const size = Math.min(...columns.map((column) => column.length));
          return list(
            Array.from({ length: size }, (_, index) => ({
              k: "tuple" as const,
              items: columns.map((column) => column[index]),
            })),
          );
        });
      case "type":
        return make((args) => typeName(args[0]));
      case "input":
        return make((args) => {
          if (args.length > 0) this.write(pyStr(args[0]));
          // Ввода в песочнице нет: значения задаёт задание, а пустая строка
          // честнее, чем бесконечное ожидание.
          return this.stdin.shift() ?? "";
        });
      default:
        return null;
    }
  }
}
