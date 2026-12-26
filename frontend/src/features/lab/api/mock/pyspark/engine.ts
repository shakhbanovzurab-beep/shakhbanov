/**
 * Разбор и выполнение учебного PySpark.
 *
 * Кластера нет, а показать результат надо, поэтому мок читает цепочку
 * вызовов датафрейма — `read → filter → groupBy → agg → orderBy → show` — и
 * считает её на строках учебного озера, которые лежат в памяти. Это не
 * интерпретатор Python: цепочка разбирается как план запроса, ровно так же,
 * как её разбирает сам Spark.
 *
 * Когда появится настоящий кластер, файл уйдёт целиком — интерфейс от него
 * не зависит, он получает те же таблицы и строки вывода.
 */

import { joinContinuations, parseChain, type Step } from "./chain";
import { SparkError, type SparkFrame, type SparkOutput } from "./frame";
import { applySteps, readSource } from "./transform";

const TERMINALS = ["show", "count", "printSchema", "collect", "first", "take"];

/**
 * Исполняет код: строит датафреймы по присваиваниям и печатает то, что
 * читатель попросил показать.
 */
export function runPySpark(source: string): SparkOutput[] {
  const frames = new Map<string, SparkFrame>();
  const outputs: SparkOutput[] = [];
  let touched = false;

  for (const line of joinContinuations(source)) {
    if (/^(from|import)\b/.test(line)) continue;

    const assignment = /^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$/.exec(line);
    const expression = assignment ? assignment[2] : line;
    const { head, steps } = parseChain(expression);

    if (head === "spark" && steps[0]?.method === "stop") continue;
    if (head === "print") continue;

    let frame: SparkFrame;
    let rest: Step[];

    if (head === "spark") {
      const loaded = readSource(steps);
      frame = loaded.frame;
      rest = loaded.rest;
      outputs.push({
        kind: "log",
        text: `Reading ${frame.source} — ${frame.rows.length} строк, ${frame.columns.length} колонок`,
      });
    } else if (frames.has(head)) {
      frame = frames.get(head)!;
      rest = steps;
    } else if (assignment) {
      // Присваивание, не связанное с датафреймом: путь, константа, параметр.
      continue;
    } else {
      throw new SparkError("NameError", `имя «${head}» не определено`);
    }

    // Терминальное действие отделяется от преобразований: оно печатает.
    // `count()` двулично: после groupBy это агрегат, а сам по себе —
    // действие, возвращающее число.
    const terminalIndex = rest.findIndex(
      (step, index) =>
        TERMINALS.includes(step.method) &&
        !(step.method === "count" && /^groupBy$|^groupby$/.test(rest[index - 1]?.method ?? "")),
    );
    const transformations = terminalIndex < 0 ? rest : rest.slice(0, terminalIndex);
    const result = applySteps(frame, transformations);
    touched = true;

    if (assignment) frames.set(assignment[1], result);
    if (terminalIndex < 0) continue;

    const terminal = rest[terminalIndex];

    if (terminal.method === "count") {
      outputs.push({ kind: "log", text: String(result.rows.length) });
      continue;
    }
    if (terminal.method === "printSchema") {
      outputs.push({
        kind: "log",
        text: ["root", ...result.columns.map((name) => ` |-- ${name}`)].join("\n"),
      });
      continue;
    }

    const size = Number(terminal.args[0] ?? (terminal.method === "first" ? 1 : 20));
    const rows = result.rows.slice(0, size);
    outputs.push({
      kind: "table",
      columns: result.columns.map((name) => ({ name, type: null })),
      rows: rows.map((row) => result.columns.map((name) => row[name] ?? null)),
      note: `${result.source} · показано ${rows.length} из ${result.rows.length}`,
    });
  }

  if (!touched) {
    throw new SparkError(
      "AnalysisException",
      "не вижу ни одного датафрейма — начните со spark.read.parquet(path)",
    );
  }
  return outputs;
}
