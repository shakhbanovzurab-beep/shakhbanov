import { afterEach, describe, expect, it, vi } from "vitest";

import type { CommandEnvironment } from "@/features/leo/lib/command-dialogue";
import { runLeoCommand } from "@/features/leo/lib/commands";
import type { LeoCommand } from "@/features/leo/types";
import { block, reader, registered, standing } from "./commands.samples";

/**
 * Пределы автономности агента.
 *
 * §9 постановки делит команды надвое. Одни ничего не теряют: перейти, показать
 * блок, запустить, проверить. Другие затирают работу читателя — перезапись
 * непустого кода, удаление ячейки, рестарт ядра с потерей переменных,
 * установка пакетов, сброс блока, запись в аккаунт, — и требуют явного
 * подтверждения.
 *
 * Весь этот заслон стоит здесь, в браузере, и только здесь: живое состояние
 * блока есть у него одного, а граф в этот момент стоит на прерывании и ждёт
 * квитанции. Значит, и проверять его надо здесь — §14 требует по тесту на
 * каждую попытку перешагнуть предел.
 *
 * Реестр блоков не подменяется: в него ставится поддельный блок. Так
 * проверяется настоящий договор между чатом и блоками, а не выдуманный.
 */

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

describe("перезапись кода читателя", () => {
  it("спрашивает разрешения, когда в блоке уже есть чужой код", async () => {
    standing(block({ code: "df = load()" }));
    const { ask, asked } = reader("Да");

    const outcome = await run({ type: "write_code", block_id: "b1", code: "x = 1", cell_id: null }, ask);

    expect(asked).toHaveLength(1);
    expect(asked[0]).toContain("Ваш текущий код пропадёт");
    expect(outcome.ok).toBe(true);
  });

  it("отказ читателя отбивает команду, и до блока она не доходит", async () => {
    const seen = standing(block({ code: "df = load()" }));
    const { ask } = reader("Отмена");

    const outcome = await run({ type: "write_code", block_id: "b1", code: "x = 1", cell_id: null }, ask);

    expect(outcome.ok).toBe(false);
    expect(outcome.note).toBe("читатель не разрешил");
    expect(seen).toHaveLength(0);
  });

  it("пустой блок не спрашивает: терять в нём нечего", async () => {
    standing(block({ code: "   " }));
    const { ask, asked } = reader();

    const outcome = await run(
      { type: "write_code", block_id: "b1", code: "x = 1", cell_id: null },
      ask,
    );

    expect(asked).toHaveLength(0);
    expect(outcome.ok).toBe(true);
  });

  it("точечная правка разрешения не требует", async () => {
    // Она меняет названные строки, а не стирает работу читателя: остальное в
    // ячейке остаётся как было.
    standing(block({ code: "window = 30\nprint(window)" }));
    const { ask, asked } = reader();

    const outcome = await run(
      {
        type: "edit_cell_range",
        block_id: "b1",
        cell_id: null,
        first_line: 1,
        last_line: 1,
        replacement: "window = 7",
      },
      ask,
    );

    expect(asked).toHaveLength(0);
    expect(outcome.ok).toBe(true);
  });
});

describe("своя правка и чужая", () => {
  /** Переставляет блок с новым содержимым: так выглядит правка снаружи. */
  function becomes(code: string): void {
    for (const drop of registered.splice(0)) drop();
    standing(block({ code }));
  }

  it("свой же код агент переписывает молча, а чужой — только с разрешения", async () => {
    // Отличать обязательно: иначе агент либо спрашивал бы на каждом круге
    // отладки собственного решения, либо однажды стёр бы работу читателя,
    // не спросив.
    standing(block({ code: "" }));
    const { ask, asked } = reader();

    await run({ type: "write_code", block_id: "b1", code: "первая версия", cell_id: null }, ask);
    expect(asked).toHaveLength(0);

    // В блоке теперь то, что вписал агент: переписывать своё — бесплатно.
    becomes("первая версия");
    await run({ type: "write_code", block_id: "b1", code: "вторая версия", cell_id: null }, ask);
    expect(asked).toHaveLength(0);

    // А теперь в блок вмешался читатель — и это уже его работа.
    becomes("читатель дописал своё");
    await run({ type: "write_code", block_id: "b1", code: "третья версия", cell_id: null }, ask);

    expect(asked).toHaveLength(1);
    expect(asked[0]).toContain("пропадёт");
  });
});

describe("потеря работы читателя", () => {
  it("удаление непустой ячейки спрашивает", async () => {
    standing(block({ cells: [{ id: "c1", kind: "code", source: "важное", executed: false }] }));
    const { ask, asked } = reader("Отмена");

    const outcome = await run({ type: "delete_cell", block_id: "b1", cell_id: "c1" }, ask);

    expect(asked[0]).toContain("Удалить ячейку");
    expect(outcome.ok).toBe(false);
  });

  it("пустую ячейку удаляет молча", async () => {
    standing(block({ cells: [{ id: "c1", kind: "code", source: "  ", executed: false }] }));
    const { ask, asked } = reader();

    await run({ type: "delete_cell", block_id: "b1", cell_id: "c1" }, ask);

    expect(asked).toHaveLength(0);
  });

  it("рестарт живого ядра спрашивает, а нетронутого — нет", async () => {
    standing(block({ cells: [{ id: "c1", kind: "code", source: "x = 1", executed: true }] }));
    const live = reader("Отмена");

    const refused = await run({ type: "restart_kernel", block_id: "b1" }, live.ask);

    expect(live.asked[0]).toContain("Все переменные пропадут");
    expect(refused.ok).toBe(false);

    registered.splice(0).forEach((drop) => drop());
    standing(block({ cells: [{ id: "c1", kind: "code", source: "x = 1", executed: false }] }));
    const cold = reader();

    await run({ type: "restart_kernel", block_id: "b1" }, cold.ask);

    expect(cold.asked).toHaveLength(0);
  });

  it("сброс блока с работой читателя спрашивает", async () => {
    standing(block({ code: "решение читателя" }));
    const { ask, asked } = reader("Отмена");

    const outcome = await run({ type: "reset_block", block_id: "b1" }, ask);

    expect(asked[0]).toContain("к заготовке");
    expect(outcome.ok).toBe(false);
  });

  it("установка пакетов спрашивает всегда: она меняет окружение", async () => {
    standing(block());
    const { ask, asked } = reader("Отмена");

    const outcome = await run(
      { type: "install_packages", block_id: "b1", packages: ["torch"] },
      ask,
    );

    expect(asked[0]).toContain("torch");
    expect(outcome.ok).toBe(false);
  });
});
