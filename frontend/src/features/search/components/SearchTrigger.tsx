"use client";

import Link from "next/link";
import type { MouseEvent, ReactNode } from "react";

import { openCommandPalette } from "../lib/palette-events";

/**
 * Перехватывает обычный клик и открывает палитру.
 *
 * Обработчик ничего не замыкает, поэтому живёт в модуле: пересобирать его на
 * каждый рендер шапки незачем.
 */
function openFromClick(event: MouseEvent<HTMLAnchorElement>): void {
  // Клик с модификатором или средней кнопкой — это «открыть в новой
  // вкладке», его отдаём браузеру нетронутым.
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  openCommandPalette();
}

type SearchTriggerProps = {
  /** Адрес страницы поиска: остаётся настоящей ссылкой для роботов и новой вкладки. */
  href: string;
  className: string;
  children: ReactNode;
};

/**
 * Поле поиска в шапке: по клику открывает командную палитру.
 *
 * Это именно ссылка, а не кнопка: страница поиска существует, её нужно
 * отдавать поисковым роботам и открывать по Ctrl/⌘+клику в новой вкладке.
 * Обычный клик перехватываем и показываем палитру — то же, что по ⌘K.
 */
export function SearchTrigger({ href, className, children }: SearchTriggerProps) {
  return (
    <Link
      href={href}
      onClick={openFromClick}
      aria-keyshortcuts="Meta+K Control+K"
      className={className}
    >
      {children}
    </Link>
  );
}
