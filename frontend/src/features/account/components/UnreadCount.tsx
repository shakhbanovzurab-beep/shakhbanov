"use client";

import { useSyncExternalStore } from "react";

import {
  readUnread,
  serverUnread,
  subscribeUnread,
} from "@/features/notifications/lib/unread-store";

/** Больше этого числа показывается как «99+» — как на круге в шапке. */
const MAX_SHOWN = 99;

/**
 * Число непрочитанных у пункта «Уведомления» в меню кабинета.
 *
 * Круг в шапке уже сообщал «есть новое», но приводил в кабинет, где меню
 * молчало: найти, какой из семи разделов звал, читатель должен был сам. Число
 * берётся из того же живого хранилища, что и круг, — соединение с сервером
 * одно на страницу, а два места не вправе показывать разное.
 *
 * Пока непрочитанного нет, ничего не рисуется: ноль — не новость.
 */
export function UnreadCount() {
  const unread = useSyncExternalStore(subscribeUnread, readUnread, serverUnread);
  if (unread === 0) return null;

  return (
    <span className="grid min-w-[22px] flex-none place-items-center rounded-full bg-[var(--color-accent)] px-1.5 text-[12px] leading-[22px] font-bold text-[var(--color-on-accent)] tabular-nums">
      {unread > MAX_SHOWN ? `${MAX_SHOWN}+` : unread}
    </span>
  );
}
