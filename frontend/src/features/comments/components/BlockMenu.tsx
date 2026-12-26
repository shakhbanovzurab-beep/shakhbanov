"use client";

import { useState } from "react";

import type { FormatLabels } from "./format-labels";

/**
 * Типы блоков: обычный текст, заголовки и списки.
 *
 * Собраны в один список, а не разложены отдельными кнопками: шесть кнопок
 * подряд превращают пилюлю обратно в панель, а выбирают из них по одной за
 * раз. Каждый пункт показан своим же кеглем — так видно, что получится.
 */
const BLOCKS = [
  { key: "text", tag: "P", hint: "⌥⌘0", size: "15px", weight: 400 },
  { key: "h1", tag: "H1", hint: "⌥⌘1", size: "19px", weight: 700 },
  { key: "h2", tag: "H2", hint: "⌥⌘2", size: "17px", weight: 700 },
  { key: "h3", tag: "H3", hint: "⌥⌘3", size: "15px", weight: 700 },
  { key: "ol", tag: "OL", hint: "⌥⌘4", size: "15px", weight: 400 },
  { key: "ul", tag: "UL", hint: "⌥⌘5", size: "15px", weight: 400 },
] as const;

type BlockKey = (typeof BLOCKS)[number]["key"];

export function BlockMenu({ labels, onPick }: { labels: FormatLabels; onPick: (tag: string) => void }) {
  const [isOpen, setOpen] = useState(false);
  const [block, setBlock] = useState<BlockKey>("text");

  const title: Record<BlockKey, string> = {
    text: labels.text,
    h1: labels.h1,
    h2: labels.h2,
    h3: labels.h3,
    ol: labels.ol,
    ul: labels.ul,
  };

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={isOpen}
        className="flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[13px] font-semibold whitespace-nowrap transition-colors duration-[160ms] hover:bg-[color-mix(in_srgb,var(--color-bg)_18%,transparent)]"
      >
        {title[block]}
        <svg
          aria-hidden
          width="12"
          height="12"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="opacity-70 transition-transform duration-200"
          style={{ transform: isOpen ? "rotate(180deg)" : undefined }}
        >
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      {isOpen ? (
        // Раскрывается вверх: сама пилюля стоит над текстом, и список,
        // открытый вниз, лёг бы поверх той строки, которую правят.
        <ul className="absolute bottom-[calc(100%+9px)] left-1/2 z-10 min-w-[290px] -translate-x-1/2 rounded-[18px] border border-[var(--color-divider)] bg-[var(--color-bg)] p-1.5 text-[var(--color-text)] shadow-[var(--shadow-lg)]">
          {BLOCKS.map((item) => (
            <li key={item.key}>
              <button
                type="button"
                onClick={() => {
                  onPick(item.tag);
                  setBlock(item.key);
                  setOpen(false);
                }}
                className="flex w-full items-center gap-3.5 rounded-[12px] px-3.5 py-2.5 text-left transition-colors duration-[180ms] hover:bg-[var(--color-surface)]"
                style={{ background: block === item.key ? "var(--color-surface)" : "transparent" }}
              >
                <span className="flex-1" style={{ fontSize: item.size, fontWeight: item.weight }}>
                  {title[item.key]}
                </span>
                <kbd className="font-mono text-[13px] opacity-55">{item.hint}</kbd>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
