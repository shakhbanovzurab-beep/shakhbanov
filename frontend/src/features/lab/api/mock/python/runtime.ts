/**
 * Исполнитель учебного Python в браузере.
 *
 * Настоящая песочница появится позже; до тех пор задание «напишите код»
 * должно по-настоящему запускаться, иначе проверять нечего. Поэтому здесь
 * маленький интерпретатор: он считает выражения, крутит циклы, зовёт функции
 * и печатает — ровно то, что нужно первым урокам.
 *
 * Ошибки называются как в Python (`NameError`, `TypeError`, `IndexError`),
 * чтобы читатель искал их в поиске теми же словами, что и в настоящей среде.
 */

import { PyEvaluator } from "./evaluate";
import type { PyExpr, PyStatement } from "./ast";
import { BreakSignal, ContinueSignal, type Frame, type PythonRun, ReturnSignal } from "./control";
import { PySyntaxError } from "./lexer";
import { parsePython } from "./parse";
import { isObject, iterate, PyRuntimeError, type PyValue, truthy, typeName } from "./values";

class Interpreter extends PyEvaluator {
  run(body: PyStatement[]): PythonRun {
    try {
      this.execBlock(body, this.globals);
      return { stdout: this.output, error: null, globals: this.globals };
    } catch (error) {
      if (error instanceof PyRuntimeError) {
        return { stdout: this.output, error, globals: this.globals };
      }
      throw error;
    }
  }
  protected execBlock(body: PyStatement[], frame: Frame): void {
    for (const statement of body) this.exec(statement, frame);
  }
  protected exec(statement: PyStatement, frame: Frame): void {
    this.tick(statement.line);

    switch (statement.kind) {
      case "expr":
        this.eval(statement.expr, frame);
        return;

      case "assign": {
        let value = this.eval(statement.value, frame);
        if (statement.op !== null) {
          const current = this.evalTarget(statement.target, frame, statement.line);
          value = this.binary(statement.op, current, value, statement.line);
        }
        this.assign(statement.target, value, frame, statement.line);
        return;
      }

      case "if": {
        for (const branch of statement.branches) {
          if (truthy(this.eval(branch.when, frame))) {
            this.execBlock(branch.body, frame);
            return;
          }
        }
        this.execBlock(statement.fallback, frame);
        return;
      }

      case "for": {
        for (const item of iterate(this.eval(statement.source, frame))) {
          this.tick(statement.line);
          this.assign(statement.target, item, frame, statement.line);
          try {
            this.execBlock(statement.body, frame);
          } catch (signal) {
            if (signal instanceof BreakSignal) break;
            if (!(signal instanceof ContinueSignal)) throw signal;
          }
        }
        return;
      }

      case "while": {
        while (truthy(this.eval(statement.when, frame))) {
          this.tick(statement.line);
          try {
            this.execBlock(statement.body, frame);
          } catch (signal) {
            if (signal instanceof BreakSignal) break;
            if (!(signal instanceof ContinueSignal)) throw signal;
          }
        }
        return;
      }

      case "def":
        frame.set(statement.name, {
          k: "func",
          name: statement.name,
          params: statement.params,
          body: statement.body,
        });
        return;

      case "return":
        throw new ReturnSignal(statement.value ? this.eval(statement.value, frame) : null);
      case "break":
        throw new BreakSignal();
      case "continue":
        throw new ContinueSignal();
      case "pass":
      case "import":
        return;
      default:
        return;
    }
  }
  protected call(expr: Extract<PyExpr, { kind: "call" }>, frame: Frame): PyValue {
    const callee = this.eval(expr.callee, frame);
    const args = expr.args.map((arg) => this.eval(arg, frame));
    // Именованные аргументы поддержаны у `print(sep=, end=)`; остальным они
    // не нужны, поэтому просто дописываются в конец.
    const named = expr.kwargs.map((kwarg) => this.eval(kwarg.value, frame));

    if (isObject(callee) && callee.k === "builtin") {
      if (callee.name === "print") return this.print(args, expr.kwargs.map((kwarg, index) => ({ name: kwarg.name, value: named[index] })));
      return callee.call(args);
    }

    if (!isObject(callee) || callee.k !== "func") {
      throw new PyRuntimeError("TypeError", `${typeName(callee)} нельзя вызвать`);
    }

    const scope: Frame = new Map();
    callee.params.forEach((param, index) => {
      const value =
        index < args.length
          ? args[index]
          : param.fallback
            ? this.eval(param.fallback, frame)
            : undefined;
      if (value === undefined) {
        throw new PyRuntimeError(
          "TypeError",
          `${callee.name}() не хватает аргумента «${param.name}»`,
        );
      }
      scope.set(param.name, value);
    });

    try {
      this.execBlock(callee.body, scope);
    } catch (signal) {
      if (signal instanceof ReturnSignal) return signal.value;
      throw signal;
    }
    return null;
  }
}

/**
 * Разбирает и исполняет код.
 *
 * `globals` — состояние сессии: если его передать, переменные предыдущих
 * запусков видны этому, и он дописывает свои. Синтаксическая ошибка приходит
 * тем же путём, что и ошибка исполнения: читателю разница не важна, а
 * интерфейсу нужен один тип ответа.
 */
export function runPython(
  source: string,
  stdin: string[] = [],
  globals: Map<string, PyValue> = new Map(),
): PythonRun {
  try {
    const program = parsePython(source);
    return new Interpreter(stdin, globals).run(program);
  } catch (error) {
    if (error instanceof PySyntaxError) {
      return {
        stdout: "",
        error: new PyRuntimeError("SyntaxError", error.message, error.line),
        globals,
      };
    }
    throw error;
  }
}
