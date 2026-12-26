"use client";

import { useCallback } from "react";

/**
 * Стрелки прокрутки карусели.
 *
 * Двигают ленту на 300px, как в прототипе. Живут отдельным клиентским
 * компонентом, чтобы сама карусель осталась серверной.
 */
export function CarouselNav({ trackId, labels }: { trackId: string; labels: [string, string] }) {
  const scrollBy = useCallback(
    (delta: number) => () => {
      document.getElementById(trackId)?.scrollBy({ left: delta, behavior: "smooth" });
    },
    [trackId],
  );

  return (
    <div className="flex gap-1.5 @max-[760px]/app:hidden">
      {([-300, 300] as const).map((delta, index) => (
        <button
          key={delta}
          type="button"
          onClick={scrollBy(delta)}
          aria-label={labels[index]}
          className="grid size-[34px] place-items-center rounded-full border border-[var(--color-divider)] text-[15px] transition-colors hover:bg-[var(--color-surface)]"
        >
          <span aria-hidden>{delta < 0 ? "←" : "→"}</span>
        </button>
      ))}
    </div>
  );
}
