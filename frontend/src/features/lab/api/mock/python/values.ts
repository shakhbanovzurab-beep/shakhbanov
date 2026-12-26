/** Значения учебного Python и операции над ними: печать, истинность, перебор, равенство и порядок. */

import type { PyExpr, PyStatement } from "./ast";

export type PyList = { k: "list"; items: PyValue[] };

export type PyTuple = { k: "tuple"; items: PyValue[] };

export type PyDict = { k: "dict"; entries: Map<string, { key: PyValue; value: PyValue }> };

export type PyFunction = {
  k: "func";
  name: string;
  params: { name: string; fallback: PyExpr | null }[];
  body: PyStatement[];
};

export type PyBuiltin = { k: "builtin"; name: string; call: (args: PyValue[]) => PyValue };

export type PyValue =
  | number
  | string
  | boolean
  | null
  | PyList
  | PyTuple
  | PyDict
  | PyFunction
  | PyBuiltin;

export class PyRuntimeError extends Error {
  constructor(
    readonly ename: string,
    message: string,
    public line: number | null = null,
  ) {
    super(message);
    this.name = ename;
  }
}

export function list(items: PyValue[]): PyList {
  return { k: "list", items };
}

export function isObject(value: PyValue): value is PyList | PyTuple | PyDict | PyFunction | PyBuiltin {
  return typeof value === "object" && value !== null;
}

/** Ключ словаря: значения сравниваются по содержимому, как в Python. */
export function dictKey(value: PyValue): string {
  return typeof value === "string" ? `s:${value}` : `v:${JSON.stringify(value)}`;
}

/** Число как его печатает Python: целое — без дробной части, `1.0` — с ней. */
function formatNumber(value: number): string {
  if (Number.isInteger(value)) return String(value);
  if (!Number.isFinite(value)) return value > 0 ? "inf" : "-inf";
  // Питон печатает до 17 значащих цифр, отбрасывая хвост из нулей.
  return String(Number(value.toPrecision(12)));
}

/** Как `str()`: строки без кавычек. */
export function pyStr(value: PyValue): string {
  if (value === null) return "None";
  if (typeof value === "boolean") return value ? "True" : "False";
  if (typeof value === "number") return formatNumber(value);
  if (typeof value === "string") return value;
  return pyRepr(value);
}

/** Как `repr()`: строки в кавычках — так их печатают внутри списков. */
export function pyRepr(value: PyValue): string {
  if (typeof value === "string") return `'${value.replace(/'/g, "\\'")}'`;
  if (!isObject(value)) return pyStr(value);
  if (value.k === "list") return `[${value.items.map(pyRepr).join(", ")}]`;
  if (value.k === "tuple") {
    const inner = value.items.map(pyRepr).join(", ");
    return value.items.length === 1 ? `(${inner},)` : `(${inner})`;
  }
  if (value.k === "dict") {
    const pairs = [...value.entries.values()].map(
      (entry) => `${pyRepr(entry.key)}: ${pyRepr(entry.value)}`,
    );
    return `{${pairs.join(", ")}}`;
  }
  if (value.k === "func") return `<function ${value.name}>`;
  return `<built-in function ${value.name}>`;
}

export function truthy(value: PyValue): boolean {
  if (value === null || value === false) return false;
  if (value === true) return true;
  if (typeof value === "number") return value !== 0;
  if (typeof value === "string") return value.length > 0;
  if (value.k === "list" || value.k === "tuple") return value.items.length > 0;
  if (value.k === "dict") return value.entries.size > 0;
  return true;
}

export function typeName(value: PyValue): string {
  if (value === null) return "NoneType";
  if (typeof value === "boolean") return "bool";
  if (typeof value === "number") return Number.isInteger(value) ? "int" : "float";
  if (typeof value === "string") return "str";
  if (value.k === "func" || value.k === "builtin") return "function";
  return value.k;
}

export function iterate(value: PyValue): PyValue[] {
  if (typeof value === "string") return [...value];
  if (isObject(value)) {
    if (value.k === "list" || value.k === "tuple") return value.items;
    if (value.k === "dict") return [...value.entries.values()].map((entry) => entry.key);
  }
  throw new PyRuntimeError("TypeError", `${typeName(value)} не поддерживает перебор`);
}

export function equal(left: PyValue, right: PyValue): boolean {
  if (isObject(left) || isObject(right)) return pyRepr(left) === pyRepr(right);
  return left === right;
}

export function order(left: PyValue, right: PyValue): number {
  if (typeof left === "number" && typeof right === "number") return left - right;
  if (typeof left === "string" && typeof right === "string") {
    return left < right ? -1 : left > right ? 1 : 0;
  }
  if (isObject(left) && isObject(right) && left.k === right.k && left.k !== "dict") {
    const a = (left as PyList).items;
    const b = (right as PyList).items;
    for (let i = 0; i < Math.min(a.length, b.length); i += 1) {
      const step = order(a[i], b[i]);
      if (step !== 0) return step;
    }
    return a.length - b.length;
  }
  throw new PyRuntimeError(
    "TypeError",
    `нельзя сравнить ${typeName(left)} и ${typeName(right)}`,
  );
}
