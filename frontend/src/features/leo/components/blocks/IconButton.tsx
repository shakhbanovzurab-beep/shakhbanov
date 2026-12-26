"use client";

import type { ReactNode } from "react";

/** Иконка-кнопка в шапке блока кода: 24×24, приглушённая до наведения. */
export function IconButton({
  label,
  onClick,
  accent,
  done,
  children,
}: {
  label: string;
  onClick: () => void;
  accent?: boolean;
  /** Готово: знак красится шалфейным, как галочки выполненных шагов. */
  done?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="grid size-6 flex-none place-items-center rounded-[7px] transition-opacity hover:opacity-100"
      style={{
        opacity: done ? 1 : 0.6,
        color: done ? "var(--color-accent-2-700)" : accent ? "var(--color-accent)" : undefined,
      }}
    >
      <svg
        aria-hidden
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {children}
      </svg>
    </button>
  );
}
