/**
 * Квитанции о командах агента: что случилось, словами, и свежий снимок блока.
 *
 * Квитанция — единственное, что агент узнает о результате внутри хода, поэтому
 * в неё укладывается всё, по чему принимается следующее решение.
 */

import {
  listLabBlocks,
  type LabBlockSnapshot,
  type LabCommandOutcome,
} from "@/features/lab/lib/registry";
import type { ExecutionResult } from "@/features/lab/types";
import { commandText } from "@/features/leo/lib/command-text";
import { readBlockSnapshot } from "@/features/leo/lib/page-context";
import type { CommandOutcome } from "@/features/leo/types";
import type { Locale } from "@/shared/api/types";

/** Сколько текста результата укладывать в квитанцию. Столько же примет бэкенд. */
const MAX_NOTE = 1800;

export function blockOf(id: string): LabBlockSnapshot | null {
  return listLabBlocks().find((block) => block.id === id) ?? null;
}

export function clipped(text: string): string {
  return text.length > MAX_NOTE ? `${text.slice(0, MAX_NOTE)}…` : text;
}

/** Что случилось при запуске — словами, по которым агент примет решение. */
function describeResult(result: ExecutionResult | undefined, locale: Locale): string {
  if (!result) return "";

  const say = commandText(locale);
  const parts: string[] = [say.status(result.status)];
  const failure = result.outputs.find((output) => output.type === "error");
  if (failure?.type === "error") {
    const trace = failure.traceback.join("\n");
    parts.push(
      `${failure.ename}: ${failure.evalue}${trace ? `\n${trace}` : ""}`,
    );
  }

  const table = result.outputs.find((output) => output.type === "table");
  if (table?.type === "table") {
    const columns = table.columns.map((column) => column.name).join(", ");
    parts.push(say.table(columns, table.total_rows));
  }

  const printed = result.outputs
    .map((output) =>
      output.type === "stream" || output.type === "value" ? output.text : "",
    )
    .join("")
    .trim();
  if (printed) parts.push(say.printed(printed));

  return parts.join("\n");
}

/** Вердикт проверки — с перечнем того, что не зачтено. */
function describeVerdict(outcome: LabCommandOutcome, locale: Locale): string {
  const verdict = outcome.verdict;
  if (!verdict) return "";

  const say = commandText(locale);
  const failed = verdict.checks.filter((check) => !check.passed);
  const listed = failed
    .map((check) => `— ${check.label}: ${check.detail ?? ""}`)
    .join("\n");
  return [
    say.verdict(verdict.verdict, Math.round(verdict.score * 100)),
    verdict.message,
    listed,
    verdict.hint ? say.hint(verdict.hint) : "",
  ]
    .filter(Boolean)
    .join("\n");
}

/**
 * Квитанция о команде вместе со свежим снимком блока.
 *
 * Снимок едет с каждой командой, тронувшей блок, — и с правки, и с запуска.
 * Запуск кода не меняет, но меняет блок: появляется результат, ячейка
 * становится выполненной. Агент, которому об этом не сказали, продолжает
 * работать по картине, снятой в начале хода, — той самой, которую он сам и
 * поменял (§4.2).
 */
export function receipt(
  outcome: LabCommandOutcome,
  locale: Locale,
  blockId?: string,
): CommandOutcome {
  const note = [
    outcome.note,
    describeResult(outcome.result, locale),
    describeVerdict(outcome, locale),
  ]
    .filter(Boolean)
    .join("\n");
  const block = blockId === undefined ? null : blockOf(blockId);
  return {
    ok: outcome.ok,
    note: clipped(note),
    code: null,
    block: block ? readBlockSnapshot(finished(block, outcome)) : null,
  };
}

/**
 * Снимок с результатом только что закончившегося запуска.
 *
 * Реестр отдаёт снимок из состояния React, а квитанция собирается в том же
 * такте, в каком запуск вернул результат: состояние к этому моменту ещё не
 * закоммичено, и в снимке стоит результат прошлого запуска — а на первом
 * запуске не стоит ничего. Агент читал такой снимок как «блок не запускали»,
 * шёл смотреть вывод, получал отказ, запускал блок заново и застревал: у него
 * не было способа увидеть то, что он сам же и посчитал.
 *
 * Результат берётся из самой команды, а не из состояния: та сторона, которая
 * считала, знает его точно и сразу. Так же здесь чинится и другой перекос —
 * реестр ноутбука отдаёт `lastResult` последней выполненной ячейки, а запуск
 * мог идти в другую.
 */
function finished(
  block: LabBlockSnapshot,
  outcome: LabCommandOutcome,
): LabBlockSnapshot {
  return outcome.result ? { ...block, lastResult: outcome.result } : block;
}

/**
 * Квитанция о правке: к снимку добавляется код блока после неё.
 *
 * «Что стало» знает только та сторона, которая правила: у точечной правки
 * результат на сервере не восстановить, строки склеивает клиент. Этот код
 * уходит в журнал действий, по которому читатель потом видит, что именно агент
 * поменял, — и отличается от снимка тем, что снимок есть у любой команды, а
 * «что стало» бывает только у правки.
 */
export function edited(outcome: LabCommandOutcome, locale: Locale, blockId: string): CommandOutcome {
  return {
    ...receipt(outcome, locale, blockId),
    code: blockOf(blockId)?.code ?? null,
  };
}

/** Отказ читателя — квитанция на языке страницы. */
export function declined(locale: Locale): CommandOutcome {
  return { ok: false, note: commandText(locale).declined, code: null };
}

/** Блока, которому адресована команда, на странице нет. */
export function noBlock(locale: Locale): CommandOutcome {
  return { ok: false, note: commandText(locale).noBlock };
}
