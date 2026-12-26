"use client";

import { PICKER_EMOJI } from "@/features/reactions/lib/emoji";

/** Палитра «плюса»: все смайлы сеткой, уже выбранные помечены. */
export function EmojiPicker({
  label,
  mine,
  toggle,
}: {
  label: string;
  mine: ReadonlySet<string>;
  toggle: (emoji: string) => void;
}) {
  return (
    <div className="fu absolute bottom-[calc(100%+10px)] left-0 z-40 w-[312px] max-w-full rounded-[20px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-3 shadow-[var(--shadow-lg)]">
      <p className="mb-2.5 text-[11px] tracking-[0.14em] uppercase opacity-60">
        {label}
      </p>
      <div className="grid grid-cols-8 gap-1">
        {PICKER_EMOJI.map((emoji) => {
          const isMine = mine.has(emoji);
          return (
            <button
              key={emoji}
              type="button"
              onClick={() => toggle(emoji)}
              aria-pressed={isMine}
              aria-label={emoji}
              className="grid h-8 place-items-center rounded-[10px] text-[18px] transition-transform duration-150 hover:scale-[1.18] hover:bg-[var(--color-surface)]"
              // Уже выбранные помечены: в палитре из тридцати смайлов
              // иначе не видно, что стоит, а что нет.
              style={{
                background: isMine
                  ? "var(--color-accent-200)"
                  : undefined,
              }}
            >
              {emoji}
            </button>
          );
        })}
      </div>
    </div>
  );
}
