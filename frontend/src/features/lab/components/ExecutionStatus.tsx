"use client";

import { fill, type LabLabels } from "../lib/labels";
import type { RunStatus } from "../types";

/**
 * Строка состояния запуска.
 *
 * Показывает ровно одно: что сейчас с кодом. Цвет — вспомогательный признак,
 * основной — слово, поэтому состояние читается и без различения цветов, и
 * экранным диктором: `role="status"` объявляет смену, не перебивая ввод.
 */

/** Токен цвета точки под каждое состояние. */
const TONE: Record<RunStatus, string> = {
  idle: "var(--color-divider)",
  running: "var(--color-accent)",
  success: "var(--color-accent-2)",
  error: "var(--color-accent)",
  timeout: "var(--color-accent)",
  cancelled: "var(--color-divider)",
};

type ExecutionStatusProps = {
  status: RunStatus;
  labels: LabLabels;
  /** Время последнего запуска, мс. Показывается только у завершённого. */
  elapsedMs?: number | null;
  /** Номер запуска — как `In [7]` в ноутбуке. */
  executionCount?: number | null;
};

export function ExecutionStatus({
  status,
  labels,
  elapsedMs = null,
  executionCount = null,
}: ExecutionStatusProps) {
  const done = status !== "idle" && status !== "running";

  return (
    <p role="status" className="flex items-center gap-2 text-[12px] whitespace-nowrap">
      {status === "running" ? (
        <span
          aria-hidden
          className="size-3 flex-none animate-[spin_0.8s_linear_infinite] rounded-full border-2 border-[var(--color-divider)] border-t-[var(--color-accent)]"
        />
      ) : (
        <span
          aria-hidden
          className="size-2 flex-none rounded-full"
          style={{ background: TONE[status] }}
        />
      )}

      <span className={status === "idle" ? "opacity-55" : "opacity-80"}>
        {labels.status[status]}
      </span>

      {/* Время показывается только у запуска, который успел поработать:
          у остановленного оно всегда ноль и читается как сбой измерения. */}
      {done && elapsedMs !== null && elapsedMs > 0 ? (
        <span className="opacity-45">{fill(labels.elapsed, { s: (elapsedMs / 1000).toFixed(2) })}</span>
      ) : null}

      {executionCount === null ? null : (
        <span className="opacity-40 tabular-nums">[{executionCount}]</span>
      )}
    </p>
  );
}
