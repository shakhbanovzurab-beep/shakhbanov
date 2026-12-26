/**
 * Исполнение запусков в моке: три языка, сессии ядра и общий вид ответа.
 *
 * Считается всё сразу и в браузере; задержку и поток вывода добавляет
 * сборка API в `index.ts`.
 */

import type { ExecuteRequest, ExecutionResult, LabOutput, TableOutput } from "../../types";
import { getDatabase } from "./datasets";
import { runPySpark } from "./pyspark/engine";
import { SparkError } from "./pyspark/frame";
import { runPython } from "./python/runtime";
import { PyRuntimeError, type PyValue } from "./python/values";
import { parseSql, runSelect, SqlSyntaxError } from "./sql/execute";
import { SqlRuntimeError } from "./sql/memory";

/** Задержка, за которой в жизни стоит сеть и запуск процесса. */
export const LATENCY = { sql: 260, python: 180, pyspark: 900 } as const;

/** Порядковый номер запуска на сессию — как `In [7]` в ноутбуке. */
const counters = new Map<string, number>();

/**
 * Переменные сессии Python.
 *
 * Ячейки ноутбука делят одно ядро: `orders` из первой обязана быть видна во
 * второй, иначе разбор по шагам не собрать. Хранилище живёт на модуле, как и
 * само ядро жило бы на сервере; «перезапустить» в интерфейсе меняет
 * идентификатор сессии, и новая начинается пустой.
 */
const sessions = new Map<string, Map<string, PyValue>>();

function globalsOf(request: ExecuteRequest): Map<string, PyValue> {
  // Запуск без продолжения сессии получает пустое состояние и никуда его не
  // складывает: так ведёт себя обычный `python script.py`.
  if (request.keep_state !== true || request.session_id === undefined)
    return new Map();

  const existing = sessions.get(request.session_id);
  if (existing) return existing;
  const created = new Map<string, PyValue>();
  sessions.set(request.session_id, created);
  return created;
}

function nextCount(sessionId: string | undefined): number {
  const key = sessionId ?? "default";
  const value = (counters.get(key) ?? 0) + 1;
  counters.set(key, value);
  return value;
}

/**
 * Ждёт с учётом отмены.
 *
 * Без честного ожидания состояние «выполняется» не показать, а без реакции на
 * `AbortSignal` кнопка «Остановить» была бы обманом.
 */
export function wait(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        clearTimeout(timer);
        reject(new DOMException("aborted", "AbortError"));
      },
      { once: true },
    );
  });
}

export function errorOutput(
  ename: string,
  evalue: string,
  traceback: string[] = [],
): LabOutput {
  return { type: "error", ename, evalue, traceback };
}

export function result(
  status: ExecutionResult["status"],
  outputs: LabOutput[],
  startedAt: number,
  executionCount: number | null,
): ExecutionResult {
  return {
    status,
    outputs,
    elapsed_ms: Math.round(performance.now() - startedAt),
    execution_count: executionCount,
  };
}

// --- SQL -----------------------------------------------------------------

export function executeSqlNow(
  request: ExecuteRequest,
  startedAt: number,
): ExecutionResult {
  const count = nextCount(request.session_id);
  const database = getDatabase(request.dataset_id);

  if (!database) {
    return result(
      "error",
      [
        errorOutput(
          "DatasetUnavailable",
          `набор «${request.dataset_id ?? "не выбран"}» подключается вместе с учебным PostgreSQL`,
        ),
      ],
      startedAt,
      count,
    );
  }

  try {
    const query = runSelect(parseSql(request.code), database);
    const table: TableOutput = {
      type: "table",
      columns: query.columns,
      rows: query.rows,
      total_rows: query.rows.length,
      truncated: false,
      // Число строк панель печатает сама; в примечании полезнее то, чего она
      // не знает, — по какой базе запрос отработал.
      note: request.dataset_id ?? null,
    };
    return result("success", [table], startedAt, count);
  } catch (error) {
    if (error instanceof SqlSyntaxError) {
      return result(
        "error",
        [errorOutput("SqlSyntaxError", error.message, [`позиция ${error.at}`])],
        startedAt,
        count,
      );
    }
    if (error instanceof SqlRuntimeError) {
      return result(
        "error",
        [errorOutput("SqlRuntimeError", error.message)],
        startedAt,
        count,
      );
    }
    throw error;
  }
}

// --- Python --------------------------------------------------------------

export function executePythonNow(
  request: ExecuteRequest,
  startedAt: number,
): ExecutionResult {
  const count = nextCount(request.session_id);
  const run = runPython(request.code, [], globalsOf(request));
  const outputs: LabOutput[] = [];

  if (run.stdout !== "")
    outputs.push({ type: "stream", name: "stdout", text: run.stdout });

  if (run.error) {
    const place = run.error.line === null ? [] : [`строка ${run.error.line}`];
    outputs.push(errorOutput(run.error.ename, run.error.message, place));
    const status = run.error.ename === "TimeoutError" ? "timeout" : "error";
    return result(status, outputs, startedAt, count);
  }

  return result("success", outputs, startedAt, count);
}

// --- PySpark -------------------------------------------------------------

export function executePySparkNow(
  request: ExecuteRequest,
  startedAt: number,
): ExecutionResult {
  const count = nextCount(request.session_id);
  try {
    const outputs = runPySpark(request.code).map<LabOutput>((output) =>
      output.kind === "log"
        ? { type: "stream", name: "stdout", text: `${output.text}\n` }
        : {
            type: "table",
            columns: output.columns,
            rows: output.rows,
            total_rows: output.rows.length,
            truncated: false,
            note: output.note,
          },
    );
    return result("success", outputs, startedAt, count);
  } catch (error) {
    if (error instanceof SparkError) {
      return result(
        "error",
        [errorOutput(error.ename, error.message)],
        startedAt,
        count,
      );
    }
    if (error instanceof PyRuntimeError) {
      return result(
        "error",
        [errorOutput(error.ename, error.message)],
        startedAt,
        count,
      );
    }
    throw error;
  }
}
