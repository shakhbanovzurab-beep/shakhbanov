/**
 * Мок лаборатории.
 *
 * Собирает воедино три исполнителя (SQL, Python, PySpark), проверку заданий и
 * Leo. Всё считается в браузере: пока нет песочницы, интерфейс должен вести
 * себя как с настоящим бэкендом — с задержкой, отменой, ошибками и потоком
 * вывода, иначе первые же подключённые сервисы вскроют дыры в UI.
 */

import type {
  CheckRequest,
  CheckVerdict,
  DatasetSchema,
  DatasetSummary,
  ExecuteRequest,
  ExecutionResult,
  ExerciseDefinition,
  LabLeoReply,
  LabLeoRequest,
} from "../../types";
import type { ExecutionChunk, LabApi } from "../contract";

import { DATASETS, findDataset } from "./datasets";
import {
  executePySparkNow,
  executePythonNow,
  executeSqlNow,
  LATENCY,
  result,
  wait,
} from "./execution";
import { EXERCISES, findExercise } from "./exercises";
import { askLeoMock } from "./leo";

// --- Проверка заданий ----------------------------------------------------

function checkNow(request: CheckRequest): CheckVerdict {
  // Проверять здесь больше нечем и не нужно: эталонные решения и правила
  // живут в базе и наружу не выходят. Режим без бэкенда честно об этом
  // говорит, а не выносит вердикт на пустом месте.
  void request;
  return {
    verdict: "incorrect",
    score: 0,
    checks: [],
    message: "Проверка идёт на сервере — она недоступна в режиме без бэкенда.",
    hint: null,
  };
}

// --- Сборка --------------------------------------------------------------

/**
 * Поток вывода запуска.
 *
 * Мок считает всё разом, а наружу отдаёт кусками: интерфейс, который умеет
 * показывать вывод по мере поступления, нельзя проверить на ответе целиком.
 */
async function* streamExecution(
  request: ExecuteRequest,
  signal?: AbortSignal,
): AsyncIterable<ExecutionChunk> {
  const startedAt = performance.now();
  await wait(LATENCY[request.language] / 2, signal);

  const whole =
    request.language === "sql"
      ? executeSqlNow(request, startedAt)
      : request.language === "pyspark"
        ? executePySparkNow(request, startedAt)
        : executePythonNow(request, startedAt);

  yield { event: "started", execution_count: whole.execution_count };

  for (const output of whole.outputs) {
    await wait(120, signal);
    yield { event: "output", output };
  }

  yield { event: "done", result: whole };
}

export function createMockLabApi(): LabApi {
  const run = async (
    request: ExecuteRequest,
    signal: AbortSignal | undefined,
    compute: (request: ExecuteRequest, startedAt: number) => ExecutionResult,
  ): Promise<ExecutionResult> => {
    const startedAt = performance.now();
    try {
      await wait(LATENCY[request.language], signal);
    } catch {
      // Отмена — не ошибка исполнения: у неё свой статус и своя подпись.
      return result("cancelled", [], startedAt, null);
    }
    return compute(request, startedAt);
  };

  return {
    executeCode: (request, signal) => run(request, signal, executePythonNow),
    executeSql: (request, signal) => run(request, signal, executeSqlNow),
    executePySpark: (request, signal) =>
      run(request, signal, executePySparkNow),
    streamExecution,

    getExercise: async (
      id: string,
      signal?: AbortSignal,
    ): Promise<ExerciseDefinition> => {
      await wait(80, signal);
      const found = findExercise(id);
      if (!found) throw new Error(`задания «${id}» нет`);
      return found;
    },

    getExercises: async (
      filter?: { course?: string; article?: string },
      signal?: AbortSignal,
    ): Promise<ExerciseDefinition[]> => {
      await wait(80, signal);
      return EXERCISES.filter(
        (item) =>
          (!filter?.course || item.course === filter.course) &&
          (!filter?.article || item.article_slug === filter.article),
      );
    },

    checkExercise: async (
      request: CheckRequest,
      signal?: AbortSignal,
    ): Promise<CheckVerdict> => {
      await wait(320, signal);
      return checkNow(request);
    },

    askLeo: async (
      request: LabLeoRequest,
      signal?: AbortSignal,
    ): Promise<LabLeoReply> => {
      // Задержка заметная: за ответом агента стоит модель, и интерфейс должен
      // уметь ждать её, показывая, что происходит.
      await wait(700, signal);
      return askLeoMock(request.question, request.context);
    },

    getAvailableDatasets: async (course, signal): Promise<DatasetSummary[]> => {
      await wait(80, signal);
      return DATASETS.flatMap(({ id, title, kind, engine, note, courses }) =>
        !course || courses.includes(course)
          ? [{ id, title, kind, engine, note, courses }]
          : [],
      );
    },

    getDatasetSchema: async (datasetId, signal): Promise<DatasetSchema> => {
      await wait(120, signal);
      const dataset = findDataset(datasetId);
      if (!dataset) throw new Error(`нет датасета «${datasetId}»`);
      return dataset;
    },
  };
}
