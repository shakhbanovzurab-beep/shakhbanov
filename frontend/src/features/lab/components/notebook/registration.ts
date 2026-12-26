/**
 * Учёт ноутбука в реестре блоков: снимок для агента и исполнение команд.
 *
 * Вынесено из компонента намеренно. Компонент рисует, а не исполняет: когда
 * агент научился ставить пакеты, перезапускать ядро и переставлять ячейки,
 * `JupyterWorkspace` перестал помещаться в голове целиком.
 *
 * Свежее состояние приходит ссылкой, а не значением: перерегистрировать блок на
 * каждое нажатие клавиши нельзя — подписчики реестра перерисовывались бы вместе
 * с редактором.
 */

import type { MutableRefObject } from "react";

import type {
  LabBlockHandle,
  LabBlockSnapshot,
  LabCommand,
  LabCommandOutcome,
} from "../../lib/registry";
import type { LabLanguage } from "../../types";
import type { useNotebook } from "../../hooks/useNotebook";

type Notebook = ReturnType<typeof useNotebook>;

type Meta = {
  blockId: string;
  title: string;
  language: LabLanguage;
  datasetId?: string;
};

function snapshotOf(notebook: Notebook, meta: Meta): LabBlockSnapshot {
  return {
    id: meta.blockId,
    kind: "notebook",
    title: meta.title,
    language: meta.language,
    datasetId: meta.datasetId,
    code: notebook.cells
      .flatMap((cell) => (cell.kind === "code" ? [cell.source] : []))
      .join("\n\n"),
    cells: notebook.cells.map((cell) => ({
      id: cell.id,
      kind: cell.kind,
      source: cell.source,
      // Ядро держит состояние: переменная из выполненной ячейки существует,
      // из невыполненной — нет.
      executed: cell.result !== null,
    })),
    lastResult:
      notebook.cells.findLast((cell) => cell.result !== null)?.result ??
      undefined,
  };
}

/** Правка кода и ячеек: ничего не считает, только меняет содержимое. */
function edit(
  notebook: Notebook,
  command: LabCommand,
): LabCommandOutcome | null {
  const lastCode = notebook.cells.findLast((cell) => cell.kind === "code");

  switch (command.type) {
    case "write": {
      // Без указания ячейки код пишется в последнюю кодовую: именно её
      // читатель имеет в виду, когда говорит «впиши сюда».
      const target = command.cellId ?? lastCode?.id;
      if (target === undefined)
        return { ok: false, note: "В ноутбуке нет кодовых ячеек." };
      notebook.setSource(target, command.code);
      return { ok: true, note: "Код записан в ячейку." };
    }

    case "append_cell":
      notebook.add(command.kind, command.source);
      return {
        ok: true,
        note:
          command.kind === "text"
            ? "Добавил текстовую ячейку."
            : "Добавил ячейку кода.",
      };

    case "insert_cell":
      notebook.add(command.kind, command.source, command.afterCellId);
      return { ok: true, note: "Вставил ячейку." };

    case "move_cell":
      notebook.move(command.cellId, command.direction);
      return { ok: true, note: "Переставил ячейку." };

    case "delete_cell":
      notebook.remove(command.cellId);
      return { ok: true, note: "Удалил ячейку." };

    case "set_kind": {
      const cell = notebook.cells.find((item) => item.id === command.cellId);
      if (!cell) return { ok: false, note: "Такой ячейки в ноутбуке нет." };
      notebook.setKind(command.cellId, command.kind);
      return {
        ok: true,
        note:
          command.kind === "text"
            ? "Ячейка стала текстовой."
            : "Ячейка стала кодовой.",
      };
    }

    default:
      return null;
  }
}

/** Управление ядром: остановка, перезапуск, сброс. */
function kernel(
  notebook: Notebook,
  command: LabCommand,
): LabCommandOutcome | null {
  switch (command.type) {
    case "stop":
      notebook.stop();
      return { ok: true, note: "Остановил счёт." };

    case "restart":
    case "reset":
      notebook.restart();
      return { ok: true, note: "Перезапустил ядро — переменные сброшены." };

    default:
      return null;
  }
}

/** Счёт: то, что уходит в песочницу и стоит процессорных секунд. */
async function compute(
  notebook: Notebook,
  command: LabCommand,
): Promise<LabCommandOutcome | null> {
  const lastCode = notebook.cells.findLast((cell) => cell.kind === "code");

  switch (command.type) {
    case "run": {
      const target = command.cellId ?? lastCode?.id;
      if (target === undefined) return { ok: false, note: "Нечего запускать." };
      const result = await notebook.runCell(target);
      return {
        ok: result?.status === "success",
        note: result === null ? "Ячейка пуста." : "Выполнил ячейку.",
        result: result ?? undefined,
      };
    }

    case "run_all": {
      const { ran, failed } = await notebook.runAll();
      return {
        ok: !failed,
        note: failed
          ? `Выполнил ${ran} ячеек и остановился на упавшей.`
          : `Выполнил все ячейки: ${ran}.`,
      };
    }

    case "install": {
      // Ставится тем же путём, что у читателя: ячейкой с `%pip install`.
      // Отдельного пути установки для агента нет и быть не должно — иначе
      // пределы и квоты пришлось бы поддерживать дважды.
      const id = notebook.add(
        "code",
        `%pip install ${command.packages.join(" ")}`,
      );
      const result = await notebook.runCell(id);
      return {
        ok: result?.status === "success",
        note:
          result?.status === "success"
            ? `Поставил: ${command.packages.join(", ")}.`
            : "Установка не удалась.",
        result: result ?? undefined,
      };
    }

    default:
      return null;
  }
}

/**
 * Осмотр: читает посчитанное и спрашивает ядро, ничего не меняя.
 *
 * Ячейки не создаются и панель вывода не трогается — служебный запуск агента
 * ноутбук читателя засорять не должен. Пока блок считает, осмотр отказывает:
 * два счёта в одну сессию — это спор за одно ядро, и проиграет в нём тот, чей
 * результат нужен читателю.
 */
async function inspect(
  notebook: Notebook,
  command: LabCommand,
): Promise<LabCommandOutcome | null> {
  switch (command.type) {
    case "outputs": {
      const cell =
        command.cellId === undefined
          ? notebook.cells.findLast((item) => item.result !== null)
          : notebook.cells.find((item) => item.id === command.cellId);
      if (!cell) return { ok: false, note: "Такой ячейки в ноутбуке нет." };
      if (cell.result === null)
        return { ok: false, note: "Эту ячейку ещё не выполняли." };
      return { ok: true, note: "Вывод ячейки.", result: cell.result };
    }

    case "probe": {
      if (notebook.isBusy)
        return { ok: false, note: "Блок сейчас считает — осмотр подождёт." };
      const result = await notebook.probe(command.probe);
      if (result === null)
        return { ok: false, note: "Для этого языка такой осмотр не делается." };
      return {
        ok: result.status === "success",
        note: result.status === "success" ? "Осмотрел." : "Осмотр не удался.",
        result,
      };
    }

    default:
      return null;
  }
}

/** Собирает учётную запись ноутбука для реестра блоков. */
export function notebookHandle(
  latest: MutableRefObject<Notebook>,
  meta: Meta,
): LabBlockHandle {
  return {
    snapshot: () => snapshotOf(latest.current, meta),
    execute: async (command): Promise<LabCommandOutcome> => {
      const notebook = latest.current;
      return (
        edit(notebook, command) ??
        kernel(notebook, command) ??
        (await inspect(notebook, command)) ??
        (await compute(notebook, command)) ?? {
          ok: false,
          note: "Такой командой ноутбуком не управлять.",
        }
      );
    },
  };
}
