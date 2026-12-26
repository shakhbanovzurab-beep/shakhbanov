import { afterEach, describe, expect, it, vi } from "vitest";

import type { CommandEnvironment } from "@/features/leo/lib/command-dialogue";
import { runLeoCommand } from "@/features/leo/lib/commands";
import type { LeoCommand } from "@/features/leo/types";
import { block, reader, registered, standing } from "./commands.samples";

afterEach(() => {
  for (const drop of registered.splice(0)) drop();
  vi.unstubAllGlobals();
});

function environment(ask: CommandEnvironment["ask"], patch: Partial<CommandEnvironment> = {}) {
  return {
    locale: "ru" as const,
    navigate: () => undefined,
    ask,
    ...patch,
  };
}

async function run(
  command: LeoCommand,
  ask: CommandEnvironment["ask"],
  patch: Partial<CommandEnvironment> = {},
) {
  return runLeoCommand(command, environment(ask, patch));
}

describe("запись в аккаунт", () => {
  it("заметка спрашивает разрешения и без него не пишется", async () => {
    const called = vi.fn();
    vi.stubGlobal("fetch", called);
    const { ask, asked } = reader("Отмена");

    const outcome = await run(
      { type: "record_note", text: "про рамку окна", comment: null },
      ask,
      { articleSlug: "stl" },
    );

    expect(asked[0]).toContain("в ваши заметки");
    expect(outcome.ok).toBe(false);
    expect(called).not.toHaveBeenCalled();
  });

  it("вне материала заметке негде лежать", async () => {
    const { ask, asked } = reader();

    const outcome = await run({ type: "record_note", text: "что-то", comment: null }, ask);

    expect(outcome.ok).toBe(false);
    expect(asked).toHaveLength(0);
  });
});

describe("маршруты", () => {
  it("уводит только внутрь сайта", async () => {
    const gone: string[] = [];
    const navigate = (href: string) => void gone.push(href);
    const { ask } = reader();

    const away = await runLeoCommand(
      { type: "navigate", route: "javascript:alert(1)" as string },
      environment(ask, { navigate }),
    );
    const other = await runLeoCommand(
      { type: "navigate", route: "//evil.example" },
      environment(ask, { navigate }),
    );
    const inside = await runLeoCommand(
      { type: "navigate", route: "/lab" },
      environment(ask, { navigate }),
    );

    // Маршрут приходит от модели, то есть он недоверенный: документация Next
    // прямо предупреждает, что непроверенный адрес в push исполняется.
    expect(away.ok).toBe(false);
    expect(other.ok).toBe(false);
    expect(inside.ok).toBe(true);
    expect(gone).toEqual(["/lab"]);
  });
});

describe("чего на странице нет", () => {
  it("команда несуществующему блоку отбивается здесь же", async () => {
    // До сервера этот отказ не едет и ехать не должен: чего нет на странице,
    // того нет и в блоке, а квитанция об этом одинаково честна с обеих сторон.
    const { ask } = reader();

    const outcome = await run({ type: "run_block", block_id: "нет-такого", cell_id: null }, ask);

    expect(outcome.ok).toBe(false);
    expect(outcome.note).toContain("не открыт");
  });

  it("правка несуществующего блока даже до реестра не доходит", async () => {
    const { ask, asked } = reader();

    const outcome = await run(
      { type: "write_code", block_id: "нет-такого", code: "x = 1", cell_id: null },
      ask,
    );

    expect(outcome.ok).toBe(false);
    // И разрешения на такое не спрашивают: спрашивать не о чем.
    expect(asked).toHaveLength(0);
  });
});

describe("вопрос читателю", () => {
  it("выбранный вариант возвращается агенту", async () => {
    const { ask } = reader("Второй");

    const outcome = await run(
      { type: "ask_user", question: "Какой блок решаем?", options: ["Первый", "Второй"] },
      ask,
    );

    expect(outcome.ok).toBe(true);
    expect(outcome.note).toContain("Второй");
  });

  it("закрытый вопрос — тоже ответ", async () => {
    const { ask } = reader(null);

    const outcome = await run(
      { type: "ask_user", question: "Продолжаем?", options: ["Да", "Нет"] },
      ask,
    );

    expect(outcome.ok).toBe(false);
    expect(outcome.note).toBe("остался без ответа");
  });
});

describe("свежий снимок", () => {
  it("квитанция везёт блок таким, каким он стал", async () => {
    // §4.2: после каждой своей мутации агент получает свежий снимок. Без него
    // он работал бы по картине, снятой в начале хода, — той самой, которую сам
    // и поменял.
    standing(block({ code: "x = 1", cells: [{ id: "c1", kind: "code", source: "x = 1", executed: true }] }));
    const { ask } = reader();

    const outcome = await run({ type: "run_block", block_id: "b1", cell_id: null }, ask);

    expect(outcome.block?.id).toBe("b1");
    expect(outcome.block?.cells[0]?.executed).toBe(true);
  });
});

describe("квитанция о запуске", () => {
  /**
   * Снимок в квитанции обязан показывать только что посчитанное.
   *
   * Реестр отдаёт снимок из состояния React, а квитанция собирается в том же
   * такте, в каком запуск вернул результат: состояние ещё не закоммичено, и
   * блок выглядит незапущенным. Агент читал это как «вывода нет», шёл смотреть
   * вывод, получал отказ, запускал заново — и застревал, не увидев ни разу
   * того, что сам же посчитал.
   */
  it("несёт результат запуска, даже когда состояние блока ещё не обновилось", async () => {
    const stale = block({ id: "b1", lastResult: undefined });
    standing(stale, {
      ok: true,
      note: "Запустил «Разбор».",
      result: {
        status: "success",
        execution_count: 1,
        outputs: [],
        elapsed_ms: 12,
      },
    });
    const { ask } = reader();

    const outcome = await run({ type: "run_block", block_id: "b1", cell_id: null }, ask);

    expect(outcome.ok).toBe(true);
    expect(outcome.block?.last_result?.status).toBe("success");
    expect(outcome.block?.last_result?.execution_count).toBe(1);
  });

  it("не выдумывает результат там, где ничего не считалось", async () => {
    standing(block({ id: "b1", lastResult: undefined }));
    const { ask } = reader();

    const outcome = await run(
      { type: "write_code", block_id: "b1", code: "x = 1", cell_id: null },
      ask,
    );

    expect(outcome.ok).toBe(true);
    expect(outcome.block?.last_result ?? null).toBeNull();
  });
});
