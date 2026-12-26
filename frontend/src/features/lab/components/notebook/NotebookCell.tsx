"use client";

import type { Locale } from "@/shared/api/types";

import type { Completion } from "../../lib/complete";
import type { LabLabels } from "../../lib/labels";
import type { NotebookCell as Cell } from "../../lib/notebook-cells";
import type { LabLanguage } from "../../types";
import type { CellActions } from "./CellChrome";
import { CodeCell } from "./CodeCell";
import { TextCell } from "./TextCell";

/**
 * Ячейка ноутбука.
 *
 * Две разновидности, а не одна с флагом: у текстовой нет ни запуска, ни
 * вывода, ни номера — общий компонент с проверками `if (kind === "text")` в
 * каждой строке был бы длиннее обеих вместе.
 *
 * Раскладка повторяет привычную по Colab: слева узкая колонка с кнопкой
 * запуска и номером, справа содержимое, панель действий проявляется на
 * наведении и фокусе. Ячейка в работе отмечена полосой слева — по ней видно,
 * куда попадут Shift + Enter и куда встанет новая ячейка.
 */

/**
 * Свёрнутая ячейка.
 *
 * Одна строка вместо содержимого: первая непустая строка кода или заметки.
 * По ней ячейка узнаётся в длинном разборе, а нажатие возвращает её целиком.
 */
function CollapsedCell({
  cell,
  labels,
  onExpand,
}: {
  cell: Cell;
  labels: LabLabels;
  onExpand: () => void;
}) {
  const preview = cell.source.split("\n").find((line) => line.trim() !== "")?.trim() ?? "";

  return (
    <button
      type="button"
      onClick={onExpand}
      aria-label={labels.expandCell}
      className="flex w-full items-center gap-2 rounded-[12px] border border-[var(--color-divider)] bg-[var(--color-bg)] px-3 py-1.5 text-left transition-colors hover:border-[var(--color-accent)]"
    >
      <span
        aria-hidden
        className="w-8 flex-none font-mono text-[10.5px] opacity-35 tabular-nums"
      >
        {cell.kind === "text" ? "md" : `[${cell.result?.execution_count ?? " "}]`}
      </span>
      <span className="lab-out flex-1 truncate opacity-60">{preview}</span>
      <svg
        aria-hidden
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        className="flex-none opacity-40"
      >
        <polyline points="6 10 12 16 18 10" />
      </svg>
    </button>
  );
}

export function NotebookCellView({
  cell,
  active,
  collapsed,
  onToggleCollapse,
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
  collapsed: boolean;
  onToggleCollapse: () => void;
  language: LabLanguage;
  labels: LabLabels;
  locale: Locale;
  actions: CellActions;
  /**
   * Подсказка для этой ячейки.
   *
   * Приходит сверху, а не собирается здесь: имена, известные ядру, живут в
   * ячейках выше, и знает о них только ноутбук целиком.
   */
  complete?: (code: string, cursor: number) => Completion | null;
  /** Сессия ядра: нужна виджетам, чтобы отвечать в то же ядро. */
  session?: { id: string; language: LabLanguage };
  inputRef: (node: HTMLTextAreaElement | null) => void;
}) {
  if (collapsed) {
    return <CollapsedCell cell={cell} labels={labels} onExpand={onToggleCollapse} />;
  }

  return cell.kind === "text" ? (
    <TextCell cell={cell} active={active} labels={labels} actions={actions} />
  ) : (
    <CodeCell
      cell={cell}
      active={active}
      language={language}
      labels={labels}
      locale={locale}
      actions={actions}
      complete={complete}
      session={session}
      inputRef={inputRef}
    />
  );
}
