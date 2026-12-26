import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockLabApi } from "./index";

/**
 * Мок API учебной среды: характеризационный набор перед разрезом.
 *
 * Снимает ответы всех методов на поддельном времени: запуски трёх языков с
 * сессией, ошибками, предом шагов и отменой, поток вывода, задания, проверку,
 * Leo и наборы данных. Время поддельное — задержки и `elapsed_ms` в снимке
 * не зависят от машины.
 */

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "performance", "Date"] });
  vi.setSystemTime(new Date("2026-03-01T10:00:00Z"));
});

afterEach(() => {
  vi.useRealTimers();
});

/** Дожидается промиса, прокручивая поддельные таймеры. */
async function settle<T>(promise: Promise<T>): Promise<T> {
  await vi.runAllTimersAsync();
  return promise;
}

async function failure(promise: Promise<unknown>): Promise<string> {
  const caught = promise.catch((error: Error) => error.message);
  await vi.runAllTimersAsync();
  return (await caught) as string;
}

describe("мок API учебной среды", () => {
  it("запускает SQL, Python и PySpark с сессией, ошибками и отменой", async () => {
    const api = createMockLabApi();
    const sql = { language: "sql", dataset_id: "dvdrental", session_id: "s-sql" } as const;
    const py = { language: "python", session_id: "s-py", keep_state: true } as const;
    const spark = { language: "pyspark", session_id: "s-spark" } as const;
    const stopped = new AbortController();
    stopped.abort();
    const answers = {
      sql: await settle(api.executeSql({ ...sql, code: "SELECT name FROM language ORDER BY name" })),
      sqlNoDataset: await settle(api.executeSql({ ...sql, dataset_id: "chinook", code: "SELECT 1" })),
      sqlSyntax: await settle(api.executeSql({ ...sql, code: "SELEC 1" })),
      sqlRuntime: await settle(api.executeSql({ ...sql, code: "SELECT nope FROM film" })),
      pyFirst: await settle(api.executeCode({ ...py, code: "orders = [3, 4]\nprint(sum(orders))" })),
      pySecond: await settle(api.executeCode({ ...py, code: "orders.append(5)\nprint(orders)" })),
      pyFresh: await settle(api.executeCode({ language: "python", code: "print(orders)" })),
      pyTimeout: await settle(api.executeCode({ ...py, code: "while True:\n    pass" })),
      spark: await settle(api.executePySpark({ ...spark, code: 'spark.read.parquet("s3a://lab-datasets/taxi/trips").count()' })),
      sparkError: await settle(api.executePySpark({ ...spark, code: 'spark.read.parquet("s3a://x").show()' })),
      cancelled: await settle(api.executeCode({ ...py, code: "print(1)" }, stopped.signal)),
    };
    expect(answers).toMatchSnapshot();
  });

  it("отдаёт вывод потоком", async () => {
    const api = createMockLabApi();
    const stream = api.streamExecution?.({
      language: "python",
      session_id: "s-stream",
      code: "print('раз')\nprint(1 / 0)",
    });
    if (stream === undefined) throw new Error("потока нет");
    const chunks: unknown[] = [];
    const reading = (async () => {
      for await (const chunk of stream) chunks.push(chunk);
    })();
    await vi.runAllTimersAsync();
    await reading;
    expect(chunks).toMatchSnapshot();
  });

  it("отдаёт задания, проверку, Leo и наборы данных", async () => {
    const api = createMockLabApi();
    const all = await settle(api.getExercises());
    const answers = {
      ids: all.map((item) => [item.id, item.language, item.course, item.article_slug]),
      first: await settle(api.getExercise(all[0].id)),
      missing: await failure(api.getExercise("нет-такого")),
      byCourse: (await settle(api.getExercises({ course: all[0].course }))).map((item) => item.id),
      byArticle: (await settle(api.getExercises({ article: "нет-статьи" }))).map((item) => item.id),
      check: await settle(api.checkExercise({ exercise_id: all[0].id, code: "SELECT 1" } as never)),
      leo: await settle(api.askLeo({ question: "Почему ошибка?", context: { language: "sql", code: "SELEC 1" } } as never)),
      datasets: await settle(api.getAvailableDatasets()),
      sqlCourse: (await settle(api.getAvailableDatasets("sql"))).map((item) => item.id),
      schema: await settle(api.getDatasetSchema("dvdrental")),
      noSchema: await failure(api.getDatasetSchema("нет-набора")),
    };
    expect(answers).toMatchSnapshot();
  });
});
