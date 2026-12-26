/** Скалярные функции и агрегаты учебного SQL. */

import type { CellValue } from "../../../types";
import { compare, SqlRuntimeError, toNumber } from "./memory";

export function scalarFunction(name: string, args: CellValue[]): CellValue {
  const first = args[0] ?? null;

  switch (name) {
    case "COALESCE":
      return args.find((value) => value !== null) ?? null;
    case "NULLIF":
      return args[0] === args[1] ? null : first;
    case "UPPER":
      return first === null ? null : String(first).toUpperCase();
    case "LOWER":
      return first === null ? null : String(first).toLowerCase();
    case "LENGTH":
    case "CHAR_LENGTH":
      return first === null ? null : String(first).length;
    case "TRIM":
      return first === null ? null : String(first).trim();
    case "CONCAT":
      return args.map((value) => (value === null ? "" : String(value))).join("");
    case "CONCAT_WS":
      return args
        .slice(1)
        .filter((value) => value !== null)
        .join(String(first ?? ""));
    case "ABS":
      return first === null ? null : Math.abs(Number(first));
    case "ROUND": {
      if (first === null) return null;
      const digits = args.length > 1 ? Number(args[1]) : 0;
      const factor = 10 ** digits;
      return Math.round(Number(first) * factor) / factor;
    }
    case "FLOOR":
      return first === null ? null : Math.floor(Number(first));
    case "CEIL":
    case "CEILING":
      return first === null ? null : Math.ceil(Number(first));
    case "SUBSTRING":
    case "SUBSTR": {
      if (first === null) return null;
      const from = Number(args[1] ?? 1) - 1;
      const count = args.length > 2 ? Number(args[2]) : undefined;
      return String(first).slice(from, count === undefined ? undefined : from + count);
    }
    case "EXTRACT": {
      const field = String(first).toUpperCase();
      const value = args[1];
      if (value === null) return null;
      // Даты в учебной базе — строки ISO: год и месяц берутся из них
      // напрямую, чтобы не тянуть разбор дат ради двух полей.
      const text = String(value);
      if (field === "YEAR") return Number(text.slice(0, 4));
      if (field === "MONTH") return Number(text.slice(5, 7));
      if (field === "DAY") return Number(text.slice(8, 10));
      throw new SqlRuntimeError(`EXTRACT(${field}) в учебной среде не поддержан`);
    }
    default:
      throw new SqlRuntimeError(`функция ${name}() в учебной среде не поддержана`);
  }
}

export function aggregate(name: string, values: CellValue[], distinct: boolean, isStar: boolean): CellValue {
  const present = isStar ? values : values.filter((value) => value !== null);
  const unique = distinct ? [...new Set(present.map((value) => JSON.stringify(value)))].map(
    (value) => JSON.parse(value) as CellValue,
  ) : present;

  switch (name) {
    case "COUNT":
      return unique.length;
    case "SUM": {
      if (unique.length === 0) return null;
      return unique.reduce<number>((total, value) => total + (toNumber(value) ?? 0), 0);
    }
    case "AVG": {
      if (unique.length === 0) return null;
      const total = unique.reduce<number>((sum, value) => sum + (toNumber(value) ?? 0), 0);
      return Math.round((total / unique.length) * 1e6) / 1e6;
    }
    case "MIN":
      return unique.length === 0 ? null : unique.reduce((a, b) => (compare(a, b) <= 0 ? a : b));
    case "MAX":
      return unique.length === 0 ? null : unique.reduce((a, b) => (compare(a, b) >= 0 ? a : b));
    case "STRING_AGG":
    case "ARRAY_AGG":
      return unique.map((value) => String(value)).join(", ");
    default:
      throw new SqlRuntimeError(`агрегат ${name}() не поддержан`);
  }
}

