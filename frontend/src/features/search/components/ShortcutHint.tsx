"use client";

import { useSyncExternalStore } from "react";

/** Клавиша подсказки: маленькая клавиатурная плашка с рамкой. */
const KEY_CAP =
  "grid h-[19px] min-w-[19px] place-items-center rounded-[6px] border " +
  "border-[var(--color-divider)] bg-[var(--color-bg)] px-1 text-[11px] font-medium opacity-70";

/** Общие атрибуты обеих клавиш: один кегль, один контур — плашки одинаковые. */
const GLYPH_ATTRS = {
  width: 12,
  height: 12,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

/**
 * ⌘ рисуем контуром, а не символом U+2318.
 *
 * В моноширинном шрифте плашки этого знака нет, браузер подставляет
 * случайный запасной шрифт с другими метриками — глиф уезжает из центра
 * рамки. У фигуры центр совпадает с центром viewBox, поэтому она встаёт
 * ровно посередине на любой платформе.
 */
function CommandIcon() {
  return (
    <svg aria-hidden {...GLYPH_ATTRS}>
      <path d="M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3" />
    </svg>
  );
}

/**
 * K тоже рисуем контуром.
 *
 * Жирная буква шрифтом стояла рядом с тонким контуром ⌘ и выбивалась: у неё
 * другая насыщенность и другой наклон штриха. Тот же контур той же толщины
 * делает пару однородной.
 */
function KeyKIcon() {
  return (
    <svg aria-hidden {...GLYPH_ATTRS}>
      <path d="M8 4.5v15" />
      <path d="M17 4.5L8 13" />
      <path d="M11.6 9.6L17 19.5" />
    </svg>
  );
}

/** Платформа за время жизни вкладки не меняется, подписываться не на что. */
function subscribe(): () => void {
  return () => {};
}

/** Модификатор берём по платформе: на Apple это ⌘, везде ещё — Ctrl. */
function isApplePlatform(): boolean {
  const agent = navigator as Navigator & {
    userAgentData?: { platform?: string };
  };
  return /mac|iphone|ipad|ipod/i.test(
    agent.userAgentData?.platform ?? navigator.platform ?? "",
  );
}

/**
 * Подсказка сочетания клавиш у поля поиска: ⌘ K на Apple, Ctrl K на прочих.
 *
 * Платформа известна только браузеру, поэтому на сервере и в первом кадре
 * рисуем Ctrl — он верен для большинства читателей, а на маке подпись
 * меняется сразу после гидратации. Отрисовать сразу правильную нельзя:
 * разметка сервера и клиента разошлись бы.
 */
export function ShortcutHint({ className }: { className?: string }) {
  // Сервер отдаёт Ctrl, клиент после гидратации подставляет свой модификатор:
  // useSyncExternalStore делает эту подмену без расхождения разметки.
  const isApple = useSyncExternalStore(subscribe, isApplePlatform, () => false);

  return (
    <span
      aria-hidden
      className={`flex flex-none items-center gap-[3px] ${className ?? ""}`}
    >
      <kbd className={KEY_CAP}>{isApple ? <CommandIcon /> : "Ctrl"}</kbd>
      <kbd className={KEY_CAP}>
        <KeyKIcon />
      </kbd>
    </span>
  );
}
