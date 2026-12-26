/** Сигналы управления потоком, пределы исполнения, область видимости и итог запуска интерпретатора. */

import { PyRuntimeError, type PyValue } from "./values";

/** Прерывание цикла и возврат из функции — управляющие исключения. */
export class BreakSignal {}

export class ContinueSignal {}

export class ReturnSignal {
  constructor(readonly value: PyValue) {}
}

/** Предел шагов: бесконечный цикл в задании не должен вешать вкладку. */
export const STEP_LIMIT = 500_000;

export const OUTPUT_LIMIT = 4000;

/** Область видимости: цепочка от локальной к глобальной, как в Python. */
export type Frame = Map<string, PyValue>;

export type PythonRun = {
  stdout: string;
  error: PyRuntimeError | null;
  /** Глобальные переменные после запуска: по ним проверяется решение. */
  globals: Map<string, PyValue>;
};
