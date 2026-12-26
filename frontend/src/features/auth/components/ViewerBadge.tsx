"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

import { useViewer } from "@/features/auth/hooks/useViewer";
import {
  readUnread,
  serverUnread,
  subscribeUnread,
} from "@/features/notifications/lib/unread-store";
import type { Locale } from "@/shared/api/types";
import type { User } from "@/shared/api/account-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { localizedPath } from "@/shared/lib/locale-path";
import { Avatar } from "@/shared/ui/Avatar";

/** Больше этого числа показывается как «99+»: ширина бейджа фиксирована. */
const MAX_SHOWN = 99;

/**
 * Правый угол шапки: аватар вошедшего либо вход для гостя.
 *
 * Единственная персональная часть общего макета. Вынесена в клиент, чтобы
 * сам макет остался статическим — см. `useViewer`.
 *
 * До ответа сервера показывается гостевое состояние. Оно же достаётся
 * поисковику, и это правильно: краулер и есть гость.
 *
 * Непрочитанные уведомления считает сам аватар. Отдельный колокольчик рядом
 * занимал место второй круглой кнопкой и означал ровно то же самое: «есть
 * новое, зайди в кабинет». Круг читателя — единственная точка входа туда,
 * счётчик стоит на ней.
 */
export function ViewerBadge({ locale }: { locale: Locale }) {
  const { user } = useViewer();
  const t = getDictionary(locale);

  if (user) return <ViewerAvatar user={user} locale={locale} />;

  return (
    <Link
      href={localizedPath("/auth", locale)}
      aria-label={t.login}
      title={t.login}
      className="grid size-[34px] flex-none place-items-center rounded-full border border-[var(--color-divider)] transition-colors hover:bg-[var(--color-surface)]"
    >
      <svg aria-hidden width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
        <circle cx="12" cy="7" r="4" />
      </svg>
    </Link>
  );
}

/**
 * Круг вошедшего со счётчиком непрочитанного.
 *
 * Отдельный компонент, а не условие внутри `ViewerBadge`: подписка на живой
 * счётчик открывает поток к серверу, и для гостя его не должно существовать
 * вовсе — иначе каждая страница сайта, открытая незалогиненным читателем,
 * держала бы соединение, которое сервер закроет отказом.
 */
function ViewerAvatar({ user, locale }: { user: User; locale: Locale }) {
  const unread = useSyncExternalStore(subscribeUnread, readUnread, serverUnread);
  const t = getDictionary(locale);
  const label = unread > 0 ? `${t.account} — ${t.notifications}: ${unread}` : t.account;

  return (
    <Link
      // Пока есть непрочитанное, круг ведёт туда, где оно лежит: счётчик
      // обязан приводить к тому, что он считает.
      href={localizedPath(unread > 0 ? "/account?tab=notifications" : "/account", locale)}
      aria-label={label}
      title={unread > 0 ? label : user.display_name}
      className="relative flex-none rounded-full transition-opacity hover:opacity-80"
    >
      <Avatar
        name={user.display_name}
        src={user.avatar_url}
        size={34}
        tone="bg-[var(--color-accent-2-200)] text-[var(--color-accent-2-800)]"
      />
      {unread > 0 ? (
        <span
          aria-hidden
          className="absolute -top-1 -right-1 grid min-w-[18px] place-items-center rounded-full bg-[var(--color-accent)] px-1 text-[11px] leading-[18px] font-bold text-[var(--color-on-accent)] ring-2 ring-[var(--color-bg)]"
        >
          {unread > MAX_SHOWN ? `${MAX_SHOWN}+` : unread}
        </span>
      ) : null}
    </Link>
  );
}
