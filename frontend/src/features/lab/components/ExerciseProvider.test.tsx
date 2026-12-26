import { act, cleanup, render, waitFor } from "@testing-library/react";
import { useEffect } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { LabApi } from "../api/contract";
import { LabApiProvider } from "../api/LabApiProvider";
import { listLabBlocks, runLabCommand } from "../lib/registry";
import type { ExerciseDefinition, ExecuteRequest } from "../types";

import { ExerciseProvider, useExercise } from "./ExerciseProvider";

/**
 * Задание и его учёт в реестре блоков: характеризационный набор перед
 * разрезом провайдера.
 *
 * Тем же набором действий, что и кнопки, пользуется Leo — через реестр. Набор
 * снимает, что видит реестр и чем отвечает на каждую команду, и что ушло в
 * API. Идентификатор блока из `useId` заменён в снимке на постоянный.
 */

const EXERCISE: ExerciseDefinition = {
  id: "ex-1",
  language: "sql",
  title: "Каталог по рейтингам",
  statement: "Посчитайте фильмы каждого рейтинга.",
  requirements: ["колонки rating и n"],
  starter_code: "SELECT rating\nFROM film\n",
  dataset_id: "dvdrental",
  hints: ["COUNT(*)"],
};

type Seen = { method: string; request: unknown };

function stubApi(seen: Seen[]): LabApi {
  const answer = (method: string) => async (request: ExecuteRequest) => {
    seen.push({ method, request });
    return {
      status: "success" as const,
      outputs: [{ type: "table" as const, columns: [{ name: "rating", type: "text" }], rows: [["PG"]], total_rows: 1, truncated: false, note: null }],
      elapsed_ms: 5,
      execution_count: seen.length,
    };
  };
  return {
    executeSql: answer("executeSql"),
    executeCode: answer("executeCode"),
    executePySpark: answer("executePySpark"),
    checkExercise: async (request: unknown) => {
      seen.push({ method: "checkExercise", request });
      return { verdict: "partial", score: 0.5, checks: [], message: "почти", hint: null };
    },
  } as unknown as LabApi;
}

const phase = {} as { current: string };

function Phase() {
  const { state } = useExercise();
  useEffect(() => {
    phase.current = state.phase;
  }, [state.phase]);
  return null;
}

function blockId(): string {
  const [block] = listLabBlocks();
  if (block === undefined) throw new Error("блок не зарегистрирован");
  return block.id;
}

function stable(value: unknown, id: string): unknown {
  return JSON.parse(JSON.stringify(value).replaceAll(id, "BLOCK"));
}

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("задание в реестре блоков", () => {
  it("отдаёт снимок и исполняет команды Leo", async () => {
    const seen: Seen[] = [];
    const view = render(
      <LabApiProvider api={stubApi(seen)}>
        <ExerciseProvider exercise={EXERCISE} locale="ru">
          <Phase />
        </ExerciseProvider>
      </LabApiProvider>,
    );
    const id = blockId();
    const journal: unknown[] = [{ step: "снимок", blocks: listLabBlocks() }];
    const commands = [
      { type: "write", blockId: id, code: "SELECT rating, COUNT(*) AS n\nFROM film\nGROUP BY rating" },
      { type: "run", blockId: id },
      { type: "check", blockId: id },
      { type: "outputs", blockId: id },
      { type: "probe", blockId: id, probe: { kind: "describe", name: "film" } },
      { type: "stop", blockId: id },
      { type: "reset", blockId: id },
      { type: "run_all", blockId: id },
    ] as const;
    for (const command of commands) {
      let outcome: unknown;
      await act(async () => {
        outcome = await runLabCommand(command);
      });
      await waitFor(() => expect(phase.current).not.toBe("running"));
      journal.push({ step: command.type, outcome, blocks: listLabBlocks() });
    }
    view.unmount();
    journal.push({ step: "после размонтирования", blocks: listLabBlocks() });
    expect(stable({ journal, seen }, id)).toMatchSnapshot();
  });
});
