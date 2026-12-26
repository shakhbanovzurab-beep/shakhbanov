/** Команды осмотра: вывод блока, пробы данных в ядре и сверка ожидаемого с настоящим. */

import {
  runLabCommand,
  type LabBlockSnapshot,
  type LabCommandOutcome,
} from "@/features/lab/lib/registry";
import type { CellValue, ExecutionResult } from "@/features/lab/types";
import { blockOf, clipped, noBlock, receipt } from "@/features/leo/lib/command-receipts";
import { commandText } from "@/features/leo/lib/command-text";
import type { CommandOutcome, LeoCommand } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

/**
 * Сколько строк таблицы укладывать в квитанцию осмотра.
 *
 * Осмотр для того и нужен, чтобы увидеть данные, — поэтому строки сюда
 * попадают, в отличие от дайджеста страницы. Но пересказывать таблицу целиком
 * незачем: на трёх десятках строк видно и формат, и пустоты, и регистр.
 */
const MAX_ROWS = 30;

function cellText(value: CellValue): string {
  return value === null ? "NULL" : String(value);
}

/** Таблица словами: шапка, строки, честный остаток. */
function describeTable(result: ExecutionResult | undefined, locale: Locale): string {
  const table = result?.outputs.find((output) => output.type === "table");
  if (table?.type !== "table") return "";

  const shown = table.rows.slice(0, MAX_ROWS);
  const rest =
    table.total_rows > shown.length
      ? commandText(locale).shownRows(shown.length, table.total_rows)
      : "";
  return [
    table.columns.map((column) => column.name).join(" | "),
    ...shown.map((row) => row.map(cellText).join(" | ")),
    rest,
  ]
    .filter(Boolean)
    .join("\n");
}

/**
 * Квитанция осмотра: то же, что у обычной команды, плюс сами строки.
 *
 * Агент просил осмотр именно ради данных, и отвечать ему формой таблицы,
 * которую он и так видел в дайджесте, значило бы не ответить вовсе.
 */
function looked(outcome: LabCommandOutcome, locale: Locale): CommandOutcome {
  const base = receipt(outcome, locale);
  const rows = describeTable(outcome.result, locale);
  return rows ? { ...base, note: clipped(`${base.note}\n${rows}`) } : base;
}

/**
 * Сверка ожидаемого с настоящим.
 *
 * Считается здесь, а не на бэкенде: полный результат остался в браузере, и
 * только тут видно, какие колонки вышли на самом деле. Ожидание агент назвать
 * волен — расхождение он получит как есть.
 */
function compare(
  block: LabBlockSnapshot,
  columns: string[],
  rowCount: number | null,
  locale: Locale,
): CommandOutcome {
  const say = commandText(locale);
  const table = block.lastResult?.outputs.find(
    (output) => output.type === "table",
  );
  const actual =
    table?.type === "table" ? table.columns.map((column) => column.name) : [];
  const rows = table?.type === "table" ? table.total_rows : 0;

  // Через множества, а не перебором по массиву: колонок в учебных таблицах
  // немного, но правило одно на весь код, и исключений для «тут мало» нет.
  const wanted = new Set(columns);
  const got = new Set(actual);
  const missing = columns.filter((name) => !got.has(name));
  const extra = actual.filter((name) => !wanted.has(name));
  const parts = [
    say.columns(actual.join(", ")),
    missing.length > 0 ? say.missing(missing.join(", ")) : "",
    extra.length > 0 ? say.extra(extra.join(", ")) : "",
    rowCount === null ? say.rows(rows) : say.rowsExpected(rows, rowCount),
  ];
  const same =
    missing.length === 0 &&
    extra.length === 0 &&
    (rowCount === null || rows === rowCount);
  return { ok: same, note: clipped(parts.filter(Boolean).join("\n")) };
}

/**
 * Команды осмотра.
 *
 * Отдельной функцией, а не ветками общего разбора: осмотр ничего не меняет и
 * подтверждений не спрашивает, и держать его рядом с командами, которые
 * затирают работу читателя, значило бы однажды перепутать.
 */
export async function inspection(
  command: LeoCommand,
  locale: Locale,
): Promise<CommandOutcome | null> {
  switch (command.type) {
    case "read_outputs":
      return looked(
        await runLabCommand({
          type: "outputs",
          blockId: command.block_id,
          cellId: command.cell_id ?? undefined,
        }),
        locale,
      );

    case "describe_dataframe":
      return looked(
        await runLabCommand({
          type: "probe",
          blockId: command.block_id,
          probe: { kind: "describe", name: command.name },
        }),
        locale,
      );

    case "sample_rows":
      return looked(
        await runLabCommand({
          type: "probe",
          blockId: command.block_id,
          probe: { kind: "sample", name: command.name, limit: command.limit },
        }),
        locale,
      );

    case "list_kernel_variables":
      return looked(
        await runLabCommand({
          type: "probe",
          blockId: command.block_id,
          probe: { kind: "variables" },
        }),
        locale,
      );

    case "explain_sql":
      return looked(
        await runLabCommand({
          type: "probe",
          blockId: command.block_id,
          probe: { kind: "explain" },
        }),
        locale,
      );

    case "compare_result": {
      const block = blockOf(command.block_id);
      if (!block) return noBlock(locale);
      return compare(block, command.columns, command.row_count, locale);
    }

    default:
      return null;
  }
}
