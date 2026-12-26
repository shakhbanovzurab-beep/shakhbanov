"use client";

/** Полоса вставки ячейки между соседями ноутбука. */

/** Полоса вставки между ячейками: проявляется на наведении, как в Colab. */
export function InsertStrip({
  labels,
  onCode,
  onText,
}: {
  labels: { addCode: string; addText: string };
  onCode: () => void;
  onText: () => void;
}) {
  return (
    <div className="group relative flex h-4 items-center justify-center">
      <span
        aria-hidden
        className="absolute inset-x-2 top-1/2 h-px bg-[var(--color-divider)] opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
      />
      <div className="relative flex gap-1 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
        <button
          type="button"
          onClick={onCode}
          className="rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-2.5 py-0.5 text-[11px] whitespace-nowrap"
        >
          + {labels.addCode}
        </button>
        <button
          type="button"
          onClick={onText}
          className="rounded-full border border-[var(--color-divider)] bg-[var(--color-bg)] px-2.5 py-0.5 text-[11px] whitespace-nowrap"
        >
          + {labels.addText}
        </button>
      </div>
    </div>
  );
}
