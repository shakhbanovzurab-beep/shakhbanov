"use client";

import type { RefObject } from "react";

import type { FormatLabels } from "./format-labels";
import { PillButton } from "./PillButton";

/**
 * Поле адреса вместо системного окна браузера.
 *
 * `window.prompt` выдёргивал из страницы, выглядел чужим и в каждом браузере
 * по-своему, а вставленный в него адрес нельзя было ни увидеть на месте, ни
 * поправить. Поле встаёт в саму пилюлю, над тем фрагментом, который станет
 * ссылкой: Enter ставит ссылку, Escape отменяет.
 */
export function LinkField({
  inputRef,
  href,
  labels,
  onChange,
  onApply,
  onCancel,
}: {
  inputRef: RefObject<HTMLInputElement | null>;
  href: string;
  labels: FormatLabels;
  onChange: (value: string) => void;
  onApply: () => void;
  onCancel: () => void;
}) {
  return (
    <>
      <input
        ref={inputRef}
        type="url"
        value={href}
        aria-label={labels.linkPlace}
        placeholder={labels.linkPlace}
        // Пилюля гасит mousedown, чтобы не потерять выделение; полю адреса
        // это событие нужно, иначе в него не поставить курсор.
        onMouseDown={(event) => event.stopPropagation()}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            onApply();
          } else if (event.key === "Escape") {
            event.preventDefault();
            onCancel();
          }
        }}
        className="h-7 w-[230px] rounded-full bg-[color-mix(in_srgb,var(--color-bg)_18%,transparent)] px-3 text-[13px] outline-none placeholder:opacity-55"
      />
      <PillButton label={labels.linkApply} onPress={onApply}>
        <span className="text-[15px] font-extrabold">✓</span>
      </PillButton>
      <PillButton label={labels.linkCancel} onPress={onCancel}>
        <span className="text-[15px]">✕</span>
      </PillButton>
    </>
  );
}
