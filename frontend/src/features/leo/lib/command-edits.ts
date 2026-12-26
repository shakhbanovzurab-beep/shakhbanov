/** Правки блока: запись кода, точечная правка, ячейки, откат и сброс к заготовке. */

import { type LabCommandOutcome, runLabCommand } from "@/features/lab/lib/registry";
import { blockOf, declined, edited, noBlock } from "@/features/leo/lib/command-receipts";
import { type CommandEnvironment, confirmed } from "@/features/leo/lib/command-dialogue";
import { commandText } from "@/features/leo/lib/command-text";
import type { CommandOutcome, LeoCommand } from "@/features/leo/types";

/**
 * Код, который агент последним вписал в блок.
 *
 * По нему отличается «затираю свою же правку» от «затираю работу читателя».
 * Первое бесплатно, второе спрашивает разрешения.
 */
const written = new Map<string, string>();

/**
 * Код, который лежал в блоке до правки агента.
 *
 * Нужен откату: «верни, как было» касается его собственной правки, а не
 * работы читателя. Помнит браузер — на сервере этого не восстановить: снимок
 * страницы приезжает раз в ход и знает только то, что в блоке сейчас.
 */
const previous = new Map<string, string>();

/**
 * Команды, которые меняют код блока.
 *
 * Отдельной функцией, как осмотр и разговор: только эти команды затирают
 * работу читателя, и только им нужна память о том, что агент сам вписал в
 * блок и что лежало там до него.
 */
export async function edits(
  command: LeoCommand,
  { locale, ask }: CommandEnvironment,
): Promise<CommandOutcome | null> {
  const say = commandText(locale);
  const NO_BLOCK = noBlock(locale);
  const DECLINED = declined(locale);
  const settle = (outcome: LabCommandOutcome, blockId: string) => edited(outcome, locale, blockId);
  switch (command.type) {
    case "write_code": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;

      // Затирать свою же правку можно молча; работу читателя — только с его
      // разрешения. Пустой блок разрешения не требует: терять нечего.
      const current = block.code.trim();
      const mine = written.get(block.id);
      if (current !== "" && current !== mine?.trim()) {
        const asked = await confirmed(ask, say.replaceAsk(block.title), locale);
        if (!asked) return DECLINED;
      }

      // Прежнее содержимое запоминается до записи: восстановить его после
      // будет неоткуда, а откат должен возвращать именно его.
      if (!previous.has(block.id)) previous.set(block.id, block.code);
      const outcome = await runLabCommand({
        type: "write",
        blockId: block.id,
        code: command.code,
        cellId: command.cell_id ?? undefined,
      });
      if (outcome.ok) written.set(block.id, command.code);
      return settle(outcome, block.id);
    }

    case "edit_cell_range": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;

      // Точечная правка не спрашивает разрешения: она меняет названные строки,
      // а не стирает работу читателя. Остальное в ячейке остаётся как было.
      const cell = command.cell_id
        ? block.cells?.find((item) => item.id === command.cell_id)
        : undefined;
      const source = command.cell_id ? cell?.source : block.code;
      if (source === undefined)
        return { ok: false, note: say.noCell };

      const lines = source.split("\n");
      if (command.first_line > lines.length) {
        return { ok: false, note: say.noLine(lines.length, command.first_line) };
      }

      const replaced = [
        ...lines.slice(0, command.first_line - 1),
        ...command.replacement.split("\n"),
        ...lines.slice(command.last_line),
      ].join("\n");

      if (!previous.has(block.id)) previous.set(block.id, block.code);
      const outcome = await runLabCommand({
        type: "write",
        blockId: block.id,
        code: replaced,
        cellId: command.cell_id ?? undefined,
      });
      if (outcome.ok) written.set(block.id, replaced);
      return settle(outcome, block.id);
    }

    case "append_cell":
      return settle(
        await runLabCommand({
          type: "append_cell",
          blockId: command.block_id,
          kind: command.kind,
          source: command.source,
        }),
        command.block_id,
      );

    case "delete_cell": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;

      // Пустую ячейку удаляем молча: терять в ней нечего.
      const cell = block.cells?.find((item) => item.id === command.cell_id);
      if (
        cell &&
        cell.source.trim() !== "" &&
        !(await confirmed(ask, say.deleteCellAsk(block.title), locale))
      ) {
        return DECLINED;
      }
      return settle(
        await runLabCommand({
          type: "delete_cell",
          blockId: command.block_id,
          cellId: command.cell_id,
        }),
        command.block_id,
      );
    }

    case "insert_cell":
      return settle(
        await runLabCommand({
          type: "insert_cell",
          blockId: command.block_id,
          afterCellId: command.after_cell_id ?? undefined,
          kind: command.kind,
          source: command.source,
        }),
        command.block_id,
      );

    case "move_cell":
      return settle(
        await runLabCommand({
          type: "move_cell",
          blockId: command.block_id,
          cellId: command.cell_id,
          direction: command.direction,
        }),
        command.block_id,
      );

    case "restore_previous_code": {
      const before = previous.get(command.block_id);
      if (before === undefined)
        return { ok: false, note: say.nothingToRestore };

      const outcome = await runLabCommand({
        type: "write",
        blockId: command.block_id,
        code: before,
      });
      if (outcome.ok) {
        previous.delete(command.block_id);
        written.delete(command.block_id);
      }
      return settle(outcome, command.block_id);
    }

    case "reset_block": {
      const block = blockOf(command.block_id);
      if (!block) return NO_BLOCK;
      if (
        block.code.trim() !== "" &&
        !(await confirmed(ask, say.resetAsk(block.title), locale))
      ) {
        return DECLINED;
      }
      return settle(
        await runLabCommand({ type: "reset", blockId: command.block_id }),
        command.block_id,
      );
    }

    default:
      return null;
  }
}
