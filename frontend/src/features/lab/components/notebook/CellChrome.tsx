"use client";

/** Обвязка ячейки ноутбука: рамка, панель инструментов и её кнопки. */

import type { ReactNode } from "react";

import type { LabLabels } from "../../lib/labels";

export type CellActions = {
  onChange: (source: string) => void;
  /** Ctrl + Enter: выполнить и остаться. */
  onRun: () => void;
  /** Остановить счёт. Та же кнопка, что запускает: она же и останавливает. */
  onStop: () => void;
  /** Shift + Enter: выполнить и перейти к следующей. */
  onRunNext: () => void;
  /** Alt + Enter: выполнить и вставить новую следом. */
  onRunInsert: () => void;
  onRemove: () => void;
  onMoveUp: () => void;
  onMoveDown: () => void;
  onFocus: () => void;
};

/** Кнопка панели ячейки: только иконка, подпись — в title и для диктора. */
function ToolButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="grid size-7 place-items-center rounded-[7px] opacity-55 transition-[opacity,background-color] hover:bg-[var(--color-surface)] hover:opacity-100"
    >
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
      >
        {children}
      </svg>
    </button>
  );
}

export function CellTools({
  labels,
  actions,
  onEdit,
}: {
  labels: LabLabels;
  actions: CellActions;
  /** Правка заметки: у текстовой ячейки — единственный путь с клавиатуры. */
  onEdit?: () => void;
}) {
  return (
    <div className="flex items-center gap-0.5">
      {onEdit ? (
        <ToolButton label={labels.textEdit} onClick={onEdit}>
          <path d="M4 20h4l10-10-4-4L4 16v4z" />
          <path d="M14 6l4 4" />
        </ToolButton>
      ) : null}
      <ToolButton label={labels.moveUp} onClick={actions.onMoveUp}>
        <path d="M12 19V5" />
        <path d="M6 11l6-6 6 6" />
      </ToolButton>
      <ToolButton label={labels.moveDown} onClick={actions.onMoveDown}>
        <path d="M12 5v14" />
        <path d="M6 13l6 6 6-6" />
      </ToolButton>
      <ToolButton label={labels.deleteCell} onClick={actions.onRemove}>
        <path d="M5 7h14" />
        <path d="M9 7V5h6v2" />
        <path d="M7 7l1 12h8l1-12" />
      </ToolButton>
    </div>
  );
}

/** Оболочка ячейки: полоса активности, колонка слева, панель справа. */
export function CellShell({
  active,
  gutter,
  tools,
  children,
  onFocus,
}: {
  active: boolean;
  gutter: ReactNode;
  tools: ReactNode;
  children: ReactNode;
  onFocus: () => void;
}) {
  return (
    // Текущая ячейка определяется по фокусу: он всплывает и из поля ввода, и
    // с кнопок панели, а слушать вдобавок нажатие мыши значит навесить
    // обработчик события указателя на статический элемент — и обещать
    // клавиатуре поведение, которого у него нет.
    <div
      onFocusCapture={onFocus}
      className={`group relative grid grid-cols-[44px_minmax(0,1fr)] rounded-[12px] border transition-colors ${
        active
          ? "border-[var(--color-accent)] bg-[var(--color-bg)]"
          : "border-[var(--color-divider)] bg-[var(--color-bg)]"
      }`}
    >
      <div className="flex flex-col items-center gap-1 py-2.5">{gutter}</div>
      {/* Отступ сверху тот же, что у колонки слева: полотно кода встаёт вровень
          с кнопкой запуска, а не ниже неё. */}
      <div className="min-w-0 py-2.5 pr-2.5">{children}</div>

      {/* Панель действий висит над углом ячейки, а не занимает строку над
          содержимым: в потоке она сдвигала код вниз ровно на свою высоту, и
          кнопка запуска оказывалась выше первой строки. Своя заливка нужна,
          потому что на наведении панель ложится поверх кода. */}
      <div className="absolute top-1 right-1 z-10 rounded-[9px] bg-[var(--color-bg)] opacity-0 shadow-[var(--shadow-sm)] transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
        {tools}
      </div>
    </div>
  );
}
