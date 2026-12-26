/** Методы строк, списков и словарей учебного Python. */

import { pyRepr, typeName } from "./values";
import { PyBuiltins } from "./builtins";
import {
  dictKey,
  equal,
  isObject,
  iterate,
  list,
  order,
  type PyBuiltin,
  PyRuntimeError,
  pyStr,
  type PyValue,
} from "./values";

export class PyMethods extends PyBuiltins {
  /** Методы значений: то, что вызывают через точку. */
  protected method(target: PyValue, name: string): PyValue {
    const builtin = (call: (args: PyValue[]) => PyValue): PyBuiltin => ({ k: "builtin", name, call });

    if (typeof target === "string") {
      switch (name) {
        case "upper":
          return builtin(() => target.toUpperCase());
        case "lower":
          return builtin(() => target.toLowerCase());
        case "strip":
          return builtin(() => target.trim());
        case "title":
          return builtin(() => target.replace(/\b\p{L}/gu, (ch) => ch.toUpperCase()));
        case "split":
          return builtin((args) =>
            list(
              (args.length > 0 ? target.split(pyStr(args[0])) : target.split(/\s+/).filter(Boolean)),
            ),
          );
        case "join":
          return builtin((args) => iterate(args[0]).map(pyStr).join(target));
        case "replace":
          return builtin((args) => target.split(pyStr(args[0])).join(pyStr(args[1])));
        case "startswith":
          return builtin((args) => target.startsWith(pyStr(args[0])));
        case "endswith":
          return builtin((args) => target.endsWith(pyStr(args[0])));
        case "format":
          return builtin((args) => args.reduce<string>((text, arg) => text.replace("{}", pyStr(arg)), target));
        default:
          break;
      }
    }

    if (isObject(target) && target.k === "list") {
      switch (name) {
        case "append":
          return builtin((args) => {
            target.items.push(args[0]);
            return null;
          });
        case "extend":
          return builtin((args) => {
            target.items.push(...iterate(args[0]));
            return null;
          });
        case "sort":
          return builtin(() => {
            target.items.sort(order);
            return null;
          });
        case "reverse":
          return builtin(() => {
            target.items.reverse();
            return null;
          });
        case "count":
          return builtin((args) => target.items.filter((item) => equal(item, args[0])).length);
        case "index":
          return builtin((args) => {
            const found = target.items.findIndex((item) => equal(item, args[0]));
            if (found < 0) throw new PyRuntimeError("ValueError", `${pyRepr(args[0])} нет в списке`);
            return found;
          });
        case "pop":
          return builtin((args) => {
            const at = args.length > 0 ? this.listIndex(target, args[0], null) : target.items.length - 1;
            const [removed] = target.items.splice(at, 1);
            return removed ?? null;
          });
        default:
          break;
      }
    }

    if (isObject(target) && target.k === "dict") {
      switch (name) {
        case "keys":
          return builtin(() => list([...target.entries.values()].map((entry) => entry.key)));
        case "values":
          return builtin(() => list([...target.entries.values()].map((entry) => entry.value)));
        case "items":
          return builtin(() =>
            list(
              [...target.entries.values()].map<PyValue>((entry) => ({
                k: "tuple",
                items: [entry.key, entry.value],
              })),
            ),
          );
        case "get":
          return builtin((args) => target.entries.get(dictKey(args[0]))?.value ?? args[1] ?? null);
        default:
          break;
      }
    }

    throw new PyRuntimeError("AttributeError", `у ${typeName(target)} нет метода «${name}»`);
  }
}
