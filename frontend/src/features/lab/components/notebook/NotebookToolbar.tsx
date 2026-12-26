"use client";

import type { ReactNode } from "react";

import type { LabLabels } from "../../lib/labels";

/**
 * Панель ноутбука.
 *
 * Слева — то, чем пользуются по ходу работы: добавить ячейку, выполнить всё,
 * перезапустить ядро, посмотреть данные. Справа — то, на что смотрят:
 * готовность среды исполнения и сворачивание всех ячеек разом.
 *
 * Панель ничего не знает про ячейки: ей передают готовые действия и уже
 * посчитанные состояния. Из-за этого её видно целиком в одном экране, и она
 * не растёт вместе с ноутбуком.
 */

/** Состояние среды исполнения: цвет точки рядом с подписью. */
export type KernelState = "ready" | "busy" | "offline";

/**
 * Отдельного красного в палитре нет — тревожное на сайте везде красится
 * акцентом, — поэтому «выполняется» и «отключено» делят цвет, а различает их
 * подпись и пульсация: цвет здесь вспомогательный признак, основной — слово.
 */
const KERNEL_TONE: Record<KernelState, string> = {
  ready: "var(--color-accent-2)",
  busy: "var(--color-accent)",
  offline: "var(--color-accent)",
};

const KERNEL_LABEL: Record<KernelState, "kernelReady" | "kernelBusy" | "kernelOffline"> = {
  ready: "kernelReady",
  busy: "kernelBusy",
  offline: "kernelOffline",
};

/**
 * Кнопка панели: иконка и подпись рядом.
 *
 * Подпись видна, а не спрятана в подсказку: панель короткая, места хватает, а
 * догадываться по иконке, что означает круговая стрелка, читателю незачем.
 */
function ToolbarButton({
  label,
  onClick,
  accent,
  children,
}: {
  label: string;
  onClick: () => void;
  accent?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-1.5 rounded-[8px] px-2.5 py-1.5 text-[12.5px] whitespace-nowrap transition-colors hover:bg-[var(--color-bg)]"
      style={accent ? { color: "var(--color-accent)" } : undefined}
    >
      <svg
        aria-hidden
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {children}
      </svg>
      {label}
    </button>
  );
}

export type NotebookToolbarProps = {
  labels: LabLabels;
  kernel: KernelState;
  isBusy: boolean;
  /** Есть ли у ноутбука датасет: без него кнопка обзора данных не нужна. */
  hasDataset: boolean;
  allCollapsed: boolean;
  onAddCode: () => void;
  onAddText: () => void;
  onRunAll: () => void;
  onStop: () => void;
  onRestart: () => void;
  onToggleData: () => void;
  onToggleAll: () => void;
};

export function NotebookToolbar({
  labels,
  kernel,
  isBusy,
  hasDataset,
  allCollapsed,
  onAddCode,
  onAddText,
  onRunAll,
  onStop,
  onRestart,
  onToggleData,
  onToggleAll,
}: NotebookToolbarProps) {
  const foldLabel = allCollapsed ? labels.unfoldAll : labels.foldAll;

  return (
    // Две группы, а не авто-поле у правой: `.art-body` задаёт своему `p`
    // нулевое левое поле, и `ml-auto` на строке состояния молча пропадал —
    // статус оставался прижатым к кнопкам. Разделение группами не зависит от
    // того, чьи правила действуют на элементы внутри.
    <header className="flex flex-wrap items-center justify-between gap-y-1 border-b border-[var(--color-divider)] px-2.5 py-1.5">
      <div className="flex flex-wrap items-center gap-1">
        <ToolbarButton label={labels.addCode} onClick={onAddCode}>
          <path d="M12 5v14" />
          <path d="M5 12h14" />
        </ToolbarButton>
        <ToolbarButton label={labels.addText} onClick={onAddText}>
          <path d="M12 5v14" />
          <path d="M5 12h14" />
        </ToolbarButton>

        <span aria-hidden className="mx-1.5 h-4 w-px bg-[var(--color-divider)]" />

        {isBusy ? (
          <ToolbarButton label={labels.stop} onClick={onStop} accent>
            <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none" />
          </ToolbarButton>
        ) : (
          <ToolbarButton label={labels.runAll} onClick={onRunAll}>
            <polygon points="7 4 20 12 7 20" fill="currentColor" stroke="none" />
          </ToolbarButton>
        )}

        {/* Стрелка входит в круг, а не висит рядом: дуга кончается там же,
            где начинается хвост, и на четырнадцати точках это читается
            круговой стрелкой, а не разомкнутым кольцом с уголком. */}
        <ToolbarButton label={labels.restart} onClick={onRestart}>
          <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
          <path d="M21 3v5h-5" />
        </ToolbarButton>

        {hasDataset ? (
          <ToolbarButton label={labels.dataTitle} onClick={onToggleData}>
            <ellipse cx="12" cy="6" rx="7" ry="3" />
            <path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
            <path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3" />
          </ToolbarButton>
        ) : null}
      </div>

      <div className="flex items-center gap-1.5">
        <p className="flex items-center gap-2 text-[12.5px] whitespace-nowrap opacity-70">
          <span
            aria-hidden
            className={`size-2 flex-none rounded-full ${
              kernel === "busy" ? "animate-[pulse_1.4s_ease-in-out_infinite]" : ""
            }`}
            style={{ background: KERNEL_TONE[kernel] }}
          />
          {labels[KERNEL_LABEL[kernel]]}
        </p>

        <button
          type="button"
          onClick={onToggleAll}
          aria-expanded={!allCollapsed}
          aria-label={foldLabel}
          title={foldLabel}
          className="grid size-7 flex-none place-items-center rounded-[7px] opacity-55 transition-[opacity,background-color] hover:bg-[var(--color-bg)] hover:opacity-100"
        >
          <svg
            aria-hidden
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <polyline points={allCollapsed ? "6 10 12 16 18 10" : "6 14 12 8 18 14"} />
          </svg>
        </button>
      </div>
    </header>
  );
}
