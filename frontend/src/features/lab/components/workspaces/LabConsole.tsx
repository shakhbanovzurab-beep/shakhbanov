"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { useLabApi } from "../../api/LabApiProvider";
import { useCompletion } from "../../hooks/useCompletion";
import { useExecution } from "../../hooks/useExecution";
import { getLabLabels } from "../../lib/labels";
import { inspectBlock } from "../../lib/inspect";
import { registerLabBlock, touchLabBlock, type LabCommandOutcome } from "../../lib/registry";
import type { LabLanguage } from "../../types";
import { CodeEditor } from "../editor/CodeEditor";
import { ExecutionStatus } from "../ExecutionStatus";
import { OutputPanel } from "../OutputPanel";
import { SchemaExplorer } from "../SchemaExplorer";

/**
 * Свободная консоль: редактор, запуск, результат и обзор данных.
 *
 * То же, что задание, но без условия и проверки — место, где пробуют, а не
 * решают. Собрана из тех же частей: у читателя не должно быть ощущения, что
 * «песочница» и «задание» — два разных инструмента с разными кнопками.
 *
 * Как и задание, встаёт на учёт в реестре блоков: чат Leo пишет сюда код и
 * запускает его по просьбе читателя.
 */

export type LabConsoleProps = {
  language: LabLanguage;
  locale: Locale;
  initialCode: string;
  datasetId?: string;
  title: string;
  course?: string;
};

export function LabConsole({ language, locale, initialCode, datasetId, title }: LabConsoleProps) {
  const api = useLabApi();
  const labels = getLabLabels(locale);
  const blockId = useId();
  const [code, setCode] = useState(initialCode);
  const [showData, setShowData] = useState(false);
  const execution = useExecution(api);
  const complete = useCompletion(language, datasetId);

  const snapshot = useRef({ code, result: execution.result });
  useEffect(() => {
    snapshot.current = { code, result: execution.result };
  }, [code, execution.result]);

  const runAsync = useCallback(
    (source?: string) => {
      touchLabBlock(blockId);
      return execution.run({
        language,
        code: source ?? snapshot.current.code,
        dataset_id: datasetId,
        session_id: `console-${blockId}`,
      });
    },
    [blockId, datasetId, execution, language],
  );

  const run = useCallback(() => void runAsync(), [runAsync]);

  useEffect(
    () =>
      registerLabBlock(blockId, {
        snapshot: () => ({
          id: blockId,
          kind: "console",
          title,
          language,
          datasetId,
          code: snapshot.current.code,
          lastResult: snapshot.current.result ?? undefined,
        }),
        execute: async (command): Promise<LabCommandOutcome> => {
          switch (command.type) {
            case "write":
              setCode(command.code);
              snapshot.current = { ...snapshot.current, code: command.code };
              return { ok: true, note: `Код записан в «${title}».` };

            case "run": {
              const result = await runAsync();
              return {
                ok: result.status === "success",
                note:
                  result.status === "success"
                    ? `Запустил «${title}».`
                    : `Запуск «${title}» закончился ошибкой.`,
                result,
              };
            }

            case "stop":
              execution.stop();
              return { ok: true, note: "Остановил счёт." };

            case "reset":
              setCode(initialCode);
              execution.clear();
              return { ok: true, note: `Вернул «${title}» к исходному коду.` };

            case "outputs":
            case "probe":
              // Осмотр идёт в ту же сессию, что и запуск читателя: смотреть
              // надо в то ядро, где лежат его данные, а не в соседнее.
              return (
                (await inspectBlock(
                  api,
                  {
                    language,
                    datasetId,
                    sessionId: `console-${blockId}`,
                    query: snapshot.current.code,
                  },
                  snapshot.current.result,
                  command,
                )) ?? { ok: false, note: "Такой осмотр консоли не подходит." }
              );

            default:
              return { ok: false, note: "У консоли нет ни ячеек, ни проверки." };
          }
        },
      }),
    [api, blockId, datasetId, execution, initialCode, language, runAsync, title],
  );

  return (
    <section
      data-lab-block={blockId}
      className="lab-block my-8 overflow-hidden rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-surface)]"
    >
      <header className="flex flex-wrap items-center gap-2 border-b border-[var(--color-divider)] px-4 py-2.5">
        {/* Название языка — одно, в пилюле. Заголовок рядом с ней повторял то
            же слово другим начертанием: «SQL» и снова «SQL». Само название
            консоли живёт дальше — им подписан редактор для диктора и по нему
            Leo адресует блок, — но показывать его дважды незачем. */}
        <span className="rounded-full border border-[var(--color-divider)] px-2 py-0.5 text-[11px] font-bold tracking-[0.06em] uppercase opacity-65">
          {labels.language[language]}
        </span>

        {datasetId === undefined ? null : (
          <button
            type="button"
            onClick={() => setShowData((value) => !value)}
            aria-expanded={showData}
            className="ml-auto rounded-full px-3 py-1 text-[12.5px] opacity-60 transition-opacity hover:opacity-100"
          >
            {labels.dataTitle}
          </button>
        )}
      </header>

      {showData ? (
        <div className="border-b border-[var(--color-divider)] bg-[var(--color-bg)]">
          <SchemaExplorer datasetId={datasetId} labels={labels} />
        </div>
      ) : null}

      <CodeEditor
        value={code}
        language={language}
        onChange={(next) => {
          setCode(next);
          touchLabBlock(blockId);
        }}
        onRun={run}
        complete={complete}
        label={title}
      />

      <div className="flex flex-wrap items-center gap-2 border-t border-[var(--color-divider)] px-3 py-2.5">
        <ExecutionStatus
          status={execution.isRunning ? "running" : (execution.result?.status ?? "idle")}
          labels={labels}
          elapsedMs={execution.result?.elapsed_ms ?? null}
          executionCount={execution.result?.execution_count ?? null}
        />
        <div className="ml-auto">
          {execution.isRunning ? (
            <button
              type="button"
              onClick={execution.stop}
              className="rounded-full bg-[var(--color-bg)] px-4 py-1.5 text-[13px] font-bold"
            >
              {labels.stop}
            </button>
          ) : (
            <button
              type="button"
              onClick={run}
              title={labels.runHint}
              className="rounded-full bg-[var(--color-accent)] px-4 py-1.5 text-[13px] font-bold text-[var(--color-on-accent)] transition-opacity hover:opacity-90"
            >
              {labels.run}
            </button>
          )}
        </div>
      </div>

      <div className="border-t border-[var(--color-divider)] bg-[var(--color-bg)]">
        <OutputPanel
          result={execution.result}
          isRunning={execution.isRunning}
          live={execution.live}
          labels={labels}
          locale={locale}
          session={{ id: `console-${blockId}`, language }}
        />
      </div>
    </section>
  );
}
