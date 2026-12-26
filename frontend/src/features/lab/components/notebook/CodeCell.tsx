"use client";

/** Ячейка кода ноутбука: редактор, запуск, вывод и время выполнения. */

import { useEffect, useState } from "react";

import type { Locale } from "@/shared/api/types";

import type { Completion } from "../../lib/complete";
import { fill, type LabLabels } from "../../lib/labels";
import type { NotebookCell as Cell } from "../../lib/notebook-cells";
import type { LabLanguage } from "../../types";
import { CodeEditor } from "../editor/CodeEditor";
import { OutputPanel } from "../OutputPanel";
import { type CellActions, CellShell, CellTools } from "./CellChrome";

/**
 * Секундомер ячейки.
 *
 * Пока ячейка считает, время идёт: у запуска против настоящего кластера это
 * единственный признак, что он вообще движется, а не завис. После ответа
 * показывается то время, которое замерил исполнитель, — не то, что натикало
 * здесь: между концом счёта и перерисовкой проходит ещё несколько кадров.
 */
function Elapsed({ isRunning, elapsedMs, labels }: {
  isRunning: boolean;
  elapsedMs: number | null;
  labels: LabLabels;
}) {
  const [ticked, setTicked] = useState(0);

  // Отсчёт обнуляется не здесь, а сменой ключа при новом запуске: сброс
  // состояния прямо в эффекте — лишняя перерисовка сразу после отрисовки.
  useEffect(() => {
    if (!isRunning) return undefined;
    const started = performance.now();
    const timer = setInterval(() => setTicked(performance.now() - started), 100);
    return () => clearInterval(timer);
  }, [isRunning]);

  const ms = isRunning ? ticked : elapsedMs;
  if (ms === null) return null;

  // До десяти секунд — сотые доли, дальше они не значат ничего: разница между
  // 12.34 и 12.4 секунды читателю ни о чём не говорит.
  const seconds = ms < 10_000 ? (ms / 1000).toFixed(2) : Math.round(ms / 1000).toString();

  return (
    <span className="font-mono text-[9.5px] whitespace-nowrap opacity-35 tabular-nums">
      {fill(labels.elapsedShort, { s: seconds })}
    </span>
  );
}

export function CodeCell({
  cell,
  active,
  language,
  labels,
  locale,
  actions,
  complete,
  session,
  inputRef,
}: {
  cell: Cell;
  active: boolean;
  language: LabLanguage;
  labels: LabLabels;
  locale: Locale;
  actions: CellActions;
  complete?: (code: string, cursor: number) => Completion | null;
  session?: { id: string; language: LabLanguage };
  inputRef: (node: HTMLTextAreaElement | null) => void;
}) {
  const count = cell.result?.execution_count ?? null;

  return (
    <CellShell
      active={active}
      onFocus={actions.onFocus}
      tools={<CellTools labels={labels} actions={actions} />}
      gutter={
        <>
          {/* Пока ячейка считается, кнопка останавливает — и говорит об этом.
              Квадрат на месте стрелки был только рисунком: нажатие запускало
              ячейку заново, а бэкенд отвечал «предыдущая ещё считается». */}
          <button
            type="button"
            onClick={cell.isRunning ? actions.onStop : actions.onRun}
            aria-label={cell.isRunning ? labels.stop : labels.run}
            title={cell.isRunning ? labels.stop : `${labels.run} · ${labels.runHint}`}
            className="grid size-7 place-items-center rounded-full text-[var(--color-accent)] transition-colors hover:bg-[var(--color-surface)]"
          >
            {cell.isRunning ? (
              <svg aria-hidden width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
                <rect x="6" y="6" width="12" height="12" rx="2" />
              </svg>
            ) : (
              <svg aria-hidden width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
                <polygon points="7 4 20 12 7 20" />
              </svg>
            )}
          </button>
          <span aria-hidden className="font-mono text-[10.5px] opacity-35 tabular-nums">
            {cell.isRunning ? "[*]" : count === null ? "[ ]" : `[${count}]`}
          </span>
          {/* Ключ по ходу запуска: новый запуск — новый узел, и секундомер
              начинает с нуля, не показывая хвост прошлого. */}
          <Elapsed
            key={cell.isRunning ? "run" : "idle"}
            isRunning={cell.isRunning}
            elapsedMs={cell.result?.elapsed_ms ?? null}
            labels={labels}
          />
        </>
      }
    >
      <div className="overflow-hidden rounded-[8px]">
        <CodeEditor
          ref={inputRef}
          value={cell.source}
          language={language}
          onChange={actions.onChange}
          onRun={actions.onRun}
          onRunNext={actions.onRunNext}
          onRunInsert={actions.onRunInsert}
          complete={complete}
          minRows={2}
          label={`${labels.cellPlaceholder}`}
        />
      </div>

      {/* Оболочка результата скруглена как оболочка кода: разные радиусы
          читались как два инструмента, поставленных друг под друга. Отдельной
          панелью она при этом остаётся — светлее кода и с волосяной рамкой,
          иначе вывод сливается с тем, что его породило. */}
      {cell.result === null && !cell.isRunning ? null : (
        <div className="mt-1.5 overflow-hidden rounded-[8px] border border-[var(--color-divider)] bg-[var(--color-bg)]">
          <OutputPanel
            result={cell.result}
            isRunning={cell.isRunning}
            live={cell.live}
            labels={labels}
            locale={locale}
            session={session}
          />
        </div>
      )}
    </CellShell>
  );
}
