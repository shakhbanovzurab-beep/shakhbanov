"use client";

import { useCallback, useState } from "react";

import {
  clearReadNotifications,
  fetchNotifications,
  markAllRead,
  markNotificationsRead,
  removeNotifications,
} from "@/features/account/api/client";
import { useCursorList } from "@/features/account/lib/useCursorList";
import { publishUnread } from "@/features/notifications/lib/unread-store";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { NotificationItem } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { EmptyState, ErrorState, ListSkeleton, LoadMore } from "@/shared/ui/States";
import { useToast } from "@/shared/ui/Toaster";

import { NotificationRow } from "./NotificationRow";

type Filter = "all" | "unread";

/**
 * Лента уведомлений.
 *
 * Прежде вкладка запрашивала `/notifications/?limit=30` и ожидала массив, а
 * получала страницу с полем `items` — то есть падала на первом же обращении к
 * `.length`. Вместе с тем ни одного уведомления в системе не создавалось:
 * ответы и голоса их не порождали. Вкладка была пустой ровно потому, что
 * пустой была таблица.
 *
 * Теперь это лента: курсорная подгрузка, отметка прочитанного (по одному и
 * целиком), удаление, фильтр непрочитанного и переход прямо к реплике.
 * Счётчик в шапке обновляется тем же ответом, что и список, — своим событием,
 * а не отдельным запросом.
 *
 * Push здесь не настраивается: все каналы уведомлений — письма, колокольчик
 * и push — живут в «Настройках», чтобы искать их в одном месте.
 */
export function NotificationsTab({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [filter, setFilter] = useState<Filter>("all");

  const load = useCallback(
    (cursor: string | null, signal: AbortSignal) =>
      fetchNotifications({ cursor, unread: filter === "unread" }, signal),
    [filter],
  );
  const list = useCursorList<NotificationItem>(filter, load, t.loadFailed);

  const readOne = useCallback(
    async (item: NotificationItem) => {
      if (!item.is_unread) return;
      // Оптимистично: отметка обратима и ничего не разрушает.
      list.replace((items) =>
        items.map((row) => (row.id === item.id ? { ...row, is_unread: false } : row)),
      );
      try {
        publishUnread((await markNotificationsRead(item.group_ids)).unread);
      } catch {
        list.replace((items) =>
          items.map((row) => (row.id === item.id ? { ...row, is_unread: true } : row)),
        );
      }
    },
    [list],
  );

  const readAll = useCallback(async () => {
    list.replace((items) => items.map((row) => ({ ...row, is_unread: false })));
    try {
      publishUnread((await markAllRead()).unread);
      if (filter === "unread") list.reload();
    } catch (caught) {
      list.reload();
      notify(errorMessage(caught, t.actionFailed), "error");
    }
  }, [filter, list, notify, t.actionFailed]);

  const remove = useCallback(
    async (item: NotificationItem) => {
      list.replace((items) => items.filter((row) => row.id !== item.id));
      try {
        publishUnread((await removeNotifications(item.group_ids)).unread);
      } catch (caught) {
        list.reload();
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [list, notify, t.actionFailed],
  );

  const clearRead = useCallback(async () => {
    list.replace((items) => items.filter((row) => row.is_unread));
    try {
      await clearReadNotifications();
      notify(t.notifCleared);
    } catch (caught) {
      list.reload();
      notify(errorMessage(caught, t.actionFailed), "error");
    }
  }, [list, notify, t.actionFailed, t.notifCleared]);

  const unread = list.items.filter((item) => item.is_unread).length;

  return (
    <>
      <div className="mb-4 flex flex-wrap items-baseline gap-3.5">
        <h2 className="m-0 text-[26px] tracking-[-0.03em]">{t.notifications}</h2>
        <span className="text-[14px] opacity-60">
          {unread} {t.unread}
        </span>
        <span className="flex-1" />
        <div role="group" aria-label={t.filter} className="flex gap-1.5">
          {(["all", "unread"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              aria-pressed={filter === key}
              className="rounded-full px-3 py-1.5 text-[13px] font-bold"
              style={{
                background: filter === key ? "var(--color-bg)" : "transparent",
                opacity: filter === key ? 1 : 0.6,
              }}
            >
              {key === "all" ? t.filterAll : t.filterUnread}
            </button>
          ))}
        </div>
      </div>

      {list.items.length > 0 ? (
        <div className="mb-3 flex flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => void readAll()}
            disabled={unread === 0}
            className="lift rounded-full border border-[var(--color-divider)] px-4 py-2 text-[13px] font-bold hover:bg-[var(--color-bg)] disabled:opacity-45"
          >
            {t.markAllRead}
          </button>
          <button
            type="button"
            onClick={() => void clearRead()}
            className="lift rounded-full px-3.5 py-2 text-[13px] font-bold opacity-70 hover:bg-[var(--color-bg)] hover:opacity-100"
          >
            {t.notifClearRead}
          </button>
        </div>
      ) : null}

      {list.status === "loading" ? (
        <ListSkeleton rows={5} height={82} label={t.loading} />
      ) : null}

      {list.status === "error" ? (
        <ErrorState
          message={list.error ?? t.loadFailed}
          retryLabel={t.retry}
          onRetry={list.reload}
        />
      ) : null}

      {list.status === "ready" && list.items.length === 0 ? (
        <EmptyState
          title={filter === "unread" ? t.notifAllReadTitle : t.notifEmptyTitle}
          lead={filter === "unread" ? t.notifAllReadLead : t.notifEmptyLead}
        />
      ) : null}

      {list.status === "ready" && list.items.length > 0 ? (
        <ul className="flex flex-col">
          {list.items.map((item) => (
            <NotificationRow key={item.id} item={item} locale={locale} readOne={readOne} remove={remove} />
          ))}
        </ul>
      ) : null}

      {list.cursor ? (
        <LoadMore
          label={t.loadMore}
          loadingLabel={t.loading}
          isLoading={list.isLoadingMore}
          onClick={list.loadMore}
        />
      ) : null}
    </>
  );
}
