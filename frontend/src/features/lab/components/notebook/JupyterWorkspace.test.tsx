import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { LabApi } from "../../api/contract";
import { LabApiProvider } from "../../api/LabApiProvider";
import { listLabBlocks, runLabCommand, type LabCommand } from "../../lib/registry";
import type { ExecuteRequest } from "../../types";

import { JupyterWorkspace } from "./JupyterWorkspace";

/**
 * Ноутбук в реестре блоков: характеризационный набор перед разрезом хука
 * ячеек.
 *
 * Команды Leo правят и запускают ноутбук теми же операциями, что и кнопки:
 * запись, добавление, вставка, перестановка, удаление, смена вида, запуск
 * ячейки и всех подряд, перезапуск ядра. Набор снимает снимок блока и ответ
 * после каждой команды и то, что ушло в API. Идентификаторы `useId`
 * заменены в снимке на постоянные.
 */

type Seen = { method: string; request: unknown };

function stubApi(seen: Seen[]): LabApi {
  const run = async (request: ExecuteRequest) => {
    seen.push({ method: "executeCode", request });
    const failing = request.code.includes("raise");
    return {
      status: failing ? ("error" as const) : ("success" as const),
      outputs: failing
        ? [{ type: "error" as const, ename: "ValueError", evalue: "плохо", traceback: [] }]
        : [{ type: "stream" as const, name: "stdout" as const, text: `ok: ${request.code.slice(0, 12)}\n` }],
      elapsed_ms: 3,
      execution_count: seen.length,
    };
  };
  return { executeCode: run, executeSql: run, executePySpark: run } as unknown as LabApi;
}

/** Заменяет идентификаторы `useId` и производные от них на порядковые. */
function stable(value: unknown): unknown {
  const ids = new Map<string, string>();
  return JSON.parse(
    JSON.stringify(value).replace(/«[^»]+»|:r[0-9a-z]+:/g, (id) => {
      if (!ids.has(id)) ids.set(id, `«id${ids.size + 1}»`);
      return ids.get(id) ?? id;
    }),
  );
}

afterEach(() => {
  cleanup();
  window.localStorage.clear();
});

describe("ноутбук в реестре блоков", () => {
  it("правится и считается командами Leo", async () => {
    vi.stubGlobal("requestAnimationFrame", (tick: FrameRequestCallback) => setTimeout(() => tick(0), 0));
    const seen: Seen[] = [];
    render(
      <LabApiProvider api={stubApi(seen)}>
        <JupyterWorkspace
          language="python"
          locale="ru"
          title="Разбор"
          initialCells={[
            { kind: "text", source: "# Заголовок" },
            { kind: "code", source: "x = 1" },
          ]}
        />
      </LabApiProvider>,
    );
    const [block] = listLabBlocks();
    const id = block.id;
    const cellIds = () => listLabBlocks()[0].cells?.map((cell) => cell.id) ?? [];
    const journal: unknown[] = [{ step: "снимок", block: listLabBlocks()[0] }];

    const step = async (name: string, command: LabCommand) => {
      let outcome: unknown;
      await act(async () => {
        outcome = await runLabCommand(command);
      });
      journal.push({ step: name, outcome, block: listLabBlocks()[0] });
    };

    const [, code] = cellIds();
    await step("запись", { type: "write", blockId: id, cellId: code, code: "y = x + 1\nprint(y)" });
    await step("добавление", { type: "append_cell", blockId: id, kind: "code", source: "print('конец')" });
    await step("вставка", { type: "insert_cell", blockId: id, afterCellId: code, kind: "text", source: "Пояснение" });
    await step("перестановка", { type: "move_cell", blockId: id, cellId: code, direction: 1 });
    await step("смена вида", { type: "set_kind", blockId: id, cellId: cellIds()[0], kind: "code" });
    await step("запуск ячейки", { type: "run", blockId: id, cellId: code });
    await step("вывод", { type: "outputs", blockId: id, cellId: code });
    await step("добавление падающей", { type: "append_cell", blockId: id, kind: "code", source: "raise ValueError" });
    await step("всё подряд", { type: "run_all", blockId: id });
    await step("удаление", { type: "delete_cell", blockId: id, cellId: cellIds()[1] });
    await step("перезапуск", { type: "restart", blockId: id });
    await step("сброс", { type: "reset", blockId: id });
    expect(stable({ journal, seen })).toMatchSnapshot();
    vi.unstubAllGlobals();
  });
});
