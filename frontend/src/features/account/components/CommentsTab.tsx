"use client";

import { useCallback, useState } from "react";

import { deleteComment, fetchMyComments, updateComment } from "@/features/account/api/client";
import { useCursorList } from "@/features/account/lib/useCursorList";
import { errorMessage } from "@/shared/api/browser";
import type { Locale } from "@/shared/api/types";
import type { ModerationStatus, MyComment } from "@/shared/api/activity-types";
import { getDictionary } from "@/shared/i18n/dictionary";
import { EmptyState, ErrorState, ListSkeleton, LoadMore } from "@/shared/ui/States";
import { useToast } from "@/shared/ui/Toaster";

import { CommentCard } from "./CommentCard";

/** Фильтры совпадают с состояниями премодерации: своё «в очереди» видно тоже. */
const FILTERS = ["all", "approved", "pending", "rejected"] as const;
type Filter = (typeof FILTERS)[number];

/**
 * Личный центр управления комментариями.
 *
 * Раздел показывал заглушку «готовится»: данных для него на бэкенде не было
 * вовсе, хотя комментарии читателя лежали в той же таблице, что и все
 * остальные, и одного предиката по автору не хватало.
 *
 * Показываются все свои реплики, включая ждущие модерации и отклонённые.
 * Молчать о них значило бы делать вид, что текста не было: со стороны
 * исчезнувшая реплика неотличима от потери данных сайтом.
 *
 * Правка идёт по тем же правилам, что и на странице статьи, — окно в
 * полчаса, — а удаление под веткой с ответами оставляет заглушку. Это не
 * дублирование логики: и то и другое решает сервер, а вкладка лишь не
 * предлагает того, что он отвергнет.
 */
export function CommentsTab({ locale }: { locale: Locale }) {
  const t = getDictionary(locale);
  const notify = useToast();
  const [filter, setFilter] = useState<Filter>("all");
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);

  const load = useCallback(
    (cursor: string | null, signal: AbortSignal) =>
      fetchMyComments({ cursor, status: filter === "all" ? null : filter }, signal),
    [filter],
  );
  const list = useCursorList<MyComment>(filter, load, t.loadFailed);

  const save = useCallback(
    async (id: string) => {
      const text = draft.trim();
      if (!text) return;
      try {
        await updateComment(id, text);
        setEditing(null);
        notify(t.cmtSaved);
        // Правка проходит модерацию заново — состояние реплики могло
        // измениться, и показывать прежнее было бы неправдой.
        list.reload();
      } catch (caught) {
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [draft, list, notify, t.actionFailed, t.cmtSaved],
  );

  const remove = useCallback(
    async (id: string) => {
      list.replace((items) => items.filter((row) => row.id !== id));
      setConfirming(null);
      try {
        await deleteComment(id);
        notify(t.cmtDeleted);
      } catch (caught) {
        list.reload();
        notify(errorMessage(caught, t.actionFailed), "error");
      }
    },
    [list, notify, t.actionFailed, t.cmtDeleted],
  );

  const statusLabel: Record<ModerationStatus, string> = {
    approved: t.cmtApproved,
    pending: t.cmtPending,
    rejected: t.cmtRejected,
    spam: t.cmtSpam,
  };

  return (
    <>
      <div className="mb-4 flex flex-wrap items-baseline gap-3.5">
        <h2 className="m-0 text-[26px] tracking-[-0.03em]">{t.comments}</h2>
        <span className="flex-1" />
        <div role="group" aria-label={t.filter} className="flex flex-wrap gap-1.5">
          {FILTERS.map((key) => (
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
              {key === "all" ? t.filterAll : statusLabel[key]}
            </button>
          ))}
        </div>
      </div>

      {list.status === "loading" ? (
        <ListSkeleton rows={4} height={128} label={t.loading} />
      ) : null}

      {list.status === "error" ? (
        <ErrorState
          message={list.error ?? t.loadFailed}
          retryLabel={t.retry}
          onRetry={list.reload}
        />
      ) : null}

      {list.status === "ready" && list.items.length === 0 ? (
        <EmptyState title={t.cmtEmptyTitle} lead={t.cmtEmptyLead} />
      ) : null}

      {list.status === "ready" && list.items.length > 0 ? (
        <ul className="flex flex-col gap-3.5">
          {list.items.map((item) => (
            <CommentCard
              key={item.id}
              item={item}
              locale={locale}
              statusLabel={statusLabel}
              editing={editing}
              setEditing={setEditing}
              draft={draft}
              setDraft={setDraft}
              confirming={confirming}
              setConfirming={setConfirming}
              save={save}
              remove={remove}
            />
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
