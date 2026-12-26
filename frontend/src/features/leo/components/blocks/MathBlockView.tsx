"use client";

import type { MathBlock } from "@/features/leo/types";

import { Formula } from "./Formula";

/**
 * Выносная формула отдельной карточкой.
 *
 * Поле `latex` приходит без обёрток `$$` — так задано контрактом.
 */
export function MathBlockView({ block }: { block: MathBlock }) {
  return (
    <figure className="min-w-0 rounded-[16px] bg-[var(--color-surface)] px-4 py-[18px] text-center">
      <Formula latex={block.latex} display />
      {block.caption ? (
        <figcaption className="mt-2.5 text-[12px] opacity-64">{block.caption}</figcaption>
      ) : null}
    </figure>
  );
}
