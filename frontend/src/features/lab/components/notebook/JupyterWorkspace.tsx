"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";

import type { Locale } from "@/shared/api/types";

import { useCompletion } from "../../hooks/useCompletion";
import { useNotebook } from "../../hooks/useNotebook";
import { getLabLabels } from "../../lib/labels";
import type { CellSeed } from "../../lib/notebook-cells";
import { registerLabBlock, touchLabBlock } from "../../lib/registry";
import type { LabLanguage } from "../../types";
import { SchemaExplorer } from "../SchemaExplorer";
import type { CellActions } from "./CellChrome";
import { InsertStrip } from "./InsertStrip";
import { NotebookCellView } from "./NotebookCell";
import { type KernelState, NotebookToolbar } from "./NotebookToolbar";
import { notebookHandle } from "./registration";

/**
 * Ноутбук: несколько ячеек, общее ядро, привычные сочетания клавиш.
 *
 * Тот же опыт, что был в старом инструменте, — код, текст, вывод, запуск
 * всего подряд, — но собранный из тех же частей, что и задание: редактор и
 * панель вывода здесь ровно те же компоненты. Из-за этого ноутбук выглядит
 * продолжением статьи, а не встроенным чужим приложением.
 *
 * Панель сверху намеренно короткая. Ячейки добавляются там, где их
 * добавляют, — полосой между соседями и кнопками под последней, — а не
 * кнопками в шапке: в шапке им место только у того, кто не знает, где
 * читатель нажмёт.
 *
 * Ядро одно на весь ноутбук: ячейки делят переменные, и «перезапустить»
 * означает начать сессию заново, а не перезагрузить страницу.
 */

type JupyterWorkspaceProps = {
  language: LabLanguage;
  locale: Locale;
  /** Начальные ячейки: разбор из статьи, заготовка курса или пустая. */
  initialCells?: CellSeed[];
  datasetId?: string;
  title?: string;
  course?: string;
};

/** Имена ошибок, при которых среда считается неотвечающей. */
const OFFLINE_ERRORS: ReadonlySet<string> = new Set([
  "ServiceError",
  "SandboxUnavailable",
  "SandboxBusy",
]);

export function JupyterWorkspace({
  language,
  locale,
  initialCells,
  datasetId,
  title,
}: JupyterWorkspaceProps) {
  const labels = getLabLabels(locale);
  const blockId = useId();
  // Заготовка читается один раз: ячейки после этого живут своей жизнью, и
  // пересборка списка стёрла бы набранный читателем код.
  const [seeds] = useState<CellSeed[]>(
    () => initialCells ?? [{ kind: "code", source: "" }],
  );
  const notebook = useNotebook(language, seeds, datasetId);
  const [showData, setShowData] = useState(false);
  const [activeCell, setActiveCell] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(
    () => new Set(),
  );
  const complete = useCompletion(language, datasetId);

  /**
   * Код, который ядро видело до этой ячейки.
   *
   * Ядро одно на весь ноутбук: переменная из первой ячейки жива в пятой, и
   * подсказка обязана её знать. Берутся все ячейки выше, а не только
   * выполненные, — читатель, набравший ячейку и перешедший к следующей, ждёт
   * подсказку по своим именам, не запуская ничего заново.
   */
  const scopeAbove = useCallback(
    (index: number) => {
      const sources: string[] = [];
      for (let above = 0; above < index; above += 1) {
        const cell = notebook.cells[above];
        if (cell.kind === "code") sources.push(cell.source);
      }
      return sources.join("\n");
    },
    [notebook.cells],
  );

  /**
   * Состояние ядра.
   *
   * Считается по последнему запуску, а не хранится флагом: «отключено»
   * означает ровно одно — среда исполнения не ответила, — и врать об этом
   * отдельной переменной, которую забыли сбросить, нельзя.
   *
   * Не ответить она может по-разному: не доехал запрос к API (`ServiceError`
   * ставит `useExecution`) или не подключён исполнитель (`SandboxUnavailable`
   * приходит с бэкенда). Читателю это одно и то же — среда не считает, — и
   * раньше индикатор знал только первый случай.
   */
  const kernel: KernelState = notebook.isBusy
    ? "busy"
    : notebook.cells
          .findLast((cell) => cell.result !== null)
          ?.result?.outputs.some(
            (output) =>
              output.type === "error" && OFFLINE_ERRORS.has(output.ename),
          )
      ? "offline"
      : "ready";

  /**
   * Поля ввода ячеек.
   *
   * Нужны, чтобы Shift + Enter переводил фокус в следующую ячейку. Хранятся
   * в ссылке: перерисовки от них не зависят, а искать поле запросом по
   * документу значило бы завязаться на разметку.
   */
  const inputs = useRef(new Map<string, HTMLTextAreaElement>());

  const focusCell = useCallback((id: string) => {
    // Кадр ожидания: ячейку могли только что создать, и её поле появится в
    // документе лишь после отрисовки.
    requestAnimationFrame(() => {
      inputs.current.get(id)?.focus();
      setActiveCell(id);
    });
  }, []);

  // Свежее состояние ноутбука: обработчики читают его в момент вызова.
  const latest = useRef(notebook);
  useEffect(() => {
    latest.current = notebook;
  }, [notebook]);

  /** Выполняет ячейку и уходит в следующую, создавая её при нужде. */
  const runAndAdvance = useCallback(
    (id: string, insert: boolean) => {
      const current = latest.current;
      void current.runCell(id);
      const index = current.cells.findIndex((cell) => cell.id === id);
      const next = current.cells[index + 1];
      focusCell(insert || !next ? current.add("code", "", id) : next.id);
    },
    [focusCell],
  );

  useEffect(
    () =>
      registerLabBlock(
        blockId,
        notebookHandle(latest, {
          blockId,
          title: title ?? labels.notebook,
          language,
          datasetId,
        }),
      ),
    [blockId, datasetId, labels.notebook, language, title],
  );

  const actionsFor = useCallback(
    (id: string): CellActions => ({
      onChange: (source) => {
        notebook.setSource(id, source);
        touchLabBlock(blockId);
      },
      onRun: () => void notebook.runCell(id),
      onStop: notebook.stop,
      onRunNext: () => runAndAdvance(id, false),
      onRunInsert: () => runAndAdvance(id, true),
      onRemove: () => notebook.remove(id),
      onMoveUp: () => notebook.move(id, -1),
      onMoveDown: () => notebook.move(id, 1),
      onFocus: () => {
        setActiveCell(id);
        touchLabBlock(blockId);
      },
    }),
    [blockId, notebook, runAndAdvance],
  );

  const allCollapsed =
    notebook.cells.length > 0 && collapsed.size === notebook.cells.length;

  const toggleAll = useCallback(() => {
    setCollapsed((current) =>
      current.size === latest.current.cells.length
        ? new Set()
        : new Set(latest.current.cells.map((cell) => cell.id)),
    );
  }, []);

  const toggleCell = useCallback((id: string) => {
    setCollapsed((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }, []);

  return (
    <section
      aria-label={title ?? labels.notebook}
      className="lab-block my-8 overflow-hidden rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-surface)]"
      data-lab-block={blockId}
    >
      <NotebookToolbar
        labels={labels}
        kernel={kernel}
        isBusy={notebook.isBusy}
        hasDataset={datasetId !== undefined}
        allCollapsed={allCollapsed}
        onAddCode={() => focusCell(notebook.add("code"))}
        onAddText={() => focusCell(notebook.add("text"))}
        onRunAll={() => void notebook.runAll()}
        onStop={notebook.stop}
        onRestart={notebook.restart}
        onToggleData={() => setShowData((value) => !value)}
        onToggleAll={toggleAll}
      />

      {showData ? (
        <div className="border-b border-[var(--color-divider)] bg-[var(--color-bg)]">
          <SchemaExplorer datasetId={datasetId} labels={labels} />
        </div>
      ) : null}

      <div className="flex flex-col p-3">
        {notebook.cells.map((cell, index) => (
          <div key={cell.id}>
            <NotebookCellView
              cell={cell}
              active={activeCell === cell.id}
              collapsed={collapsed.has(cell.id)}
              onToggleCollapse={() => toggleCell(cell.id)}
              language={language}
              labels={labels}
              locale={locale}
              actions={actionsFor(cell.id)}
              complete={(code, cursor) =>
                complete(code, cursor, scopeAbove(index))
              }
              session={{ id: notebook.sessionId, language }}
              inputRef={(node) => {
                if (node) inputs.current.set(cell.id, node);
                else inputs.current.delete(cell.id);
              }}
            />
            <InsertStrip
              labels={labels}
              onCode={() => focusCell(notebook.add("code", "", cell.id))}
              onText={() => focusCell(notebook.add("text", "", cell.id))}
            />
          </div>
        ))}

        <p className="pt-1 text-right text-[11px] opacity-40">
          {labels.cellHint}
        </p>
      </div>
    </section>
  );
}
