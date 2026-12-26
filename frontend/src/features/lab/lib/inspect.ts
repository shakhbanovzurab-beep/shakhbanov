/**
 * Служебный осмотр: чем Leo смотрит на данные, не трогая ноутбук читателя.
 *
 * Дайджест страницы говорит, получилось или упало, и какой формы вышла
 * таблица. Чтобы понять сами данные — что лежит в переменной, какие там
 * колонки, есть ли пустоты, — надо спросить ядро, а ядро есть только здесь.
 *
 * Запуск идёт тем же сервисом и в ту же сессию, что и работа читателя:
 * отдельного пути исполнения для агента нет и быть не должно, иначе лимиты и
 * квоты пришлось бы поддерживать дважды. Но ячейки он не создаёт и в панель
 * вывода ничего не пишет — это код агента, и в ноутбуке читателя ему не место.
 *
 * Код складывается здесь, а не приезжает с бэкенда. Причина не в удобстве:
 * агент называет имя переменной, и только браузер знает, на каком языке блок,
 * — а принимать от модели готовое выражение значило бы отдать ей произвольное
 * исполнение в песочнице читателя.
 */

import type { LabApi } from "../api/contract";
import type { ExecutionResult, LabLanguage } from "../types";

import { execute } from "./execute";
import type { LabCommand, LabCommandOutcome, Probe } from "./registry";

/**
 * Переменная под служебное значение.
 *
 * Одна на весь осмотр и удаляется в конце: имя из пространства читателя
 * пропадать не должно, но и оставлять после себя мусор в его ядре незачем.
 */
const TEMP = "_leo_probe";

/** Сводка по таблице: тип, форма, колонки, пропуски. */
function describe(name: string, language: LabLanguage): string {
  if (language === "pyspark") {
    return [
      `${TEMP} = ${name}`,
      `${TEMP}.printSchema()`,
      `print("строк:", ${TEMP}.count())`,
      `del ${TEMP}`,
    ].join("\n");
  }
  return [
    `${TEMP} = ${name}`,
    `print(type(${TEMP}).__name__)`,
    `if hasattr(${TEMP}, "dtypes"):`,
    `    print("форма:", ${TEMP}.shape)`,
    `    print(${TEMP}.dtypes.to_string())`,
    `    print("пропуски:")`,
    `    print(${TEMP}.isna().sum().to_string())`,
    `else:`,
    `    print(repr(${TEMP})[:2000])`,
    `del ${TEMP}`,
  ].join("\n");
}

/** Первые строки: у SQL — из таблицы, у ядра — из переменной. */
function sample(name: string, limit: number, language: LabLanguage): string {
  if (language === "sql") return `SELECT * FROM ${name} LIMIT ${limit}`;
  if (language === "pyspark") return `${name}.limit(${limit}).toPandas()`;
  return `${name}.head(${limit})`;
}

/**
 * Что живёт в ядре.
 *
 * Через `globals()`, а не `eval` по имени: значение и так лежит рядом с
 * именем, и заводить исполнение строки там, где достаточно словаря, незачем.
 * Служебные имена и функции пропускаются — читателя интересуют его данные.
 */
const VARIABLES = [
  `for _leo_name, _leo_value in sorted(globals().items()):`,
  `    if _leo_name.startswith("_") or callable(_leo_value):`,
  `        continue`,
  `    print(_leo_name, type(_leo_value).__name__, getattr(_leo_value, "shape", ""))`,
].join("\n");

/**
 * Служебный код осмотра или `null`, если для этого языка его нет.
 *
 * `null` — это не сбой, а честный ответ: у SQL нет ядра с переменными, и
 * выдумывать для него перечень имён было бы враньём.
 */
export function probeCode(
  probe: Probe,
  language: LabLanguage,
  query: string,
): string | null {
  switch (probe.kind) {
    case "describe":
      return language === "sql" ? null : describe(probe.name, language);

    case "sample":
      return sample(probe.name, probe.limit, language);

    case "variables":
      return language === "sql" ? null : VARIABLES;

    case "explain":
      return language === "sql" && query.trim() !== ""
        ? `EXPLAIN ${query.trim().replace(/;\s*$/, "")}`
        : null;

    default:
      return null;
  }
}

/** Куда отправлять служебный запуск: та же сессия, что у читателя. */
export type ProbeTarget = {
  language: LabLanguage;
  datasetId?: string;
  sessionId: string;
  /** Делит ли блок состояние между запусками: у ноутбука — да. */
  keepState?: boolean;
  /** Код блока: нужен только плану запроса. */
  query?: string;
};

/**
 * Выполняет служебный код и отдаёт результат агенту.
 *
 * Со своим `AbortController`: осмотр не должен обрываться кнопкой
 * «Остановить», которой читатель прерывает свой счёт, и сам обрывать его
 * тоже не вправе.
 */
export async function runProbe(
  api: LabApi,
  target: ProbeTarget,
  probe: Probe,
): Promise<ExecutionResult | null> {
  const code = probeCode(probe, target.language, target.query ?? "");
  if (code === null) return null;

  return execute(
    api,
    {
      language: target.language,
      code,
      dataset_id: target.datasetId,
      session_id: target.sessionId,
      keep_state: target.keepState,
    },
    new AbortController().signal,
  );
}


/**
 * Осмотр блока без ячеек — задания и консоли.
 *
 * У ноутбука свой обработчик: там осмотр умеет читать вывод отдельной ячейки и
 * обязан считаться с тем, что ядро занято. Здесь блок один, вывод у него один,
 * и общего кода ровно столько, сколько есть.
 */
export async function inspectBlock(
  api: LabApi,
  target: ProbeTarget,
  lastResult: ExecutionResult | null | undefined,
  command: LabCommand,
): Promise<LabCommandOutcome | null> {
  switch (command.type) {
    case "outputs":
      return lastResult
        ? { ok: true, note: "Вывод блока.", result: lastResult }
        : { ok: false, note: "Этот блок ещё не запускали." };

    case "probe": {
      const result = await runProbe(api, target, command.probe);
      if (result === null)
        return { ok: false, note: "Для этого блока такой осмотр не делается." };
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
